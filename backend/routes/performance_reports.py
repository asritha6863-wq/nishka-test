"""
Performance Reports - Automated monthly report generation with AI summaries.
Configurable schedule and recipients. Uses email_service for delivery.
"""
from fastapi import APIRouter, HTTPException, Query, Body
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone, timedelta
from pydantic import BaseModel, Field
import logging
import json
import calendar

from database import db, EMERGENT_AVAILABLE, EMERGENT_LLM_KEY, LlmChat, UserMessage
from helpers.ai_models import TEXT_MODEL

router = APIRouter(prefix="/api/reports", tags=["Performance Reports"])
logger = logging.getLogger(__name__)

REPORT_SETTINGS_COL = "report_settings"
REPORT_HISTORY_COL = "report_history"
SALES_COL = "sales_invoices"
BRANCH_TARGETS_COL = "branch_sales_targets"
EMP_TARGETS_COL = "employee_sales_targets"
INCENTIVE_COL = "incentive_settings"

MONTH_NAMES = ['','January','February','March','April','May','June','July','August','September','October','November','December']

DEFAULT_SETTINGS = {
    "enabled": False,
    "schedule_day": 1,
    "schedule_hour": 8,
    "recipients": [],
    "cc_recipients": [],
    "include_ai_summary": True,
    "include_branch_comparison": True,
    "include_top_performers": True,
    "include_incentive_summary": True,
    "top_performers_count": 5
}


# ============ SETTINGS ============

@router.get("/settings")
async def get_report_settings():
    """Get report configuration settings."""
    doc = await db[REPORT_SETTINGS_COL].find_one({}, {"_id": 0})
    return doc or DEFAULT_SETTINGS


class ReportSettings(BaseModel):
    enabled: bool = False
    schedule_day: int = Field(1, ge=1, le=28)
    schedule_hour: int = Field(8, ge=0, le=23)
    recipients: List[str] = []
    cc_recipients: List[str] = []
    include_ai_summary: bool = True
    include_branch_comparison: bool = True
    include_top_performers: bool = True
    include_incentive_summary: bool = True
    top_performers_count: int = 5


@router.put("/settings")
async def update_report_settings(settings: ReportSettings):
    """Update report configuration."""
    doc = settings.dict()
    doc["updated_at"] = datetime.now(timezone.utc).isoformat()
    await db[REPORT_SETTINGS_COL].update_one({}, {"$set": doc}, upsert=True)
    return {"success": True, "settings": doc}


# ============ REPORT GENERATION ============

async def generate_report_data(month: int, year: int) -> dict:
    """Compile all data needed for the monthly performance report."""
    from_date = f"{year}-{month:02d}-01"
    last_day = calendar.monthrange(year, month)[1]
    to_date = f"{year}-{month:02d}-{last_day}"

    # Get sales data aggregated by branch and salesperson
    pipeline = [
        {"$match": {"date": {"$gte": from_date, "$lte": to_date}, "is_return": False}},
        {"$facet": {
            "by_branch": [
                {"$group": {
                    "_id": "$branch",
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                    "salespeople": {"$addToSet": "$sales_person"},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "profit": {"$sum": "$profit"},
                    "gross_wt": {"$sum": "$gross_wt"},
                    "collected_making": {"$sum": "$collected_making"}
                }},
                {"$sort": {"sales_amount": -1}}
            ],
            "by_person": [
                {"$group": {
                    "_id": {"sp": "$sales_person", "branch": "$branch"},
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "profit": {"$sum": "$profit"},
                    "gross_wt": {"$sum": "$gross_wt"}
                }},
                {"$sort": {"sales_amount": -1}}
            ],
            "overall": [
                {"$group": {
                    "_id": None,
                    "invoices": {"$addToSet": {"$cond": [{"$eq": ["$is_return", True]}, "$$REMOVE", "$invoice_no"]}},
                    "sales_amount": {"$sum": "$sales_amount"},
                    "net_amount": {"$sum": "$net_amount"},
                    "profit": {"$sum": "$profit"},
                    "gross_wt": {"$sum": "$gross_wt"}
                }}
            ]
        }}
    ]

    result = await db[SALES_COL].aggregate(pipeline).to_list(None)
    facets = result[0] if result else {"by_branch": [], "by_person": [], "overall": []}

    # Targets — GP-based (the company sets GP targets on staff; branch *sales*
    # targets are largely unset, which previously made every branch read 0%).
    # Branch GP target = Σ of that branch's salespeople GP targets.
    emp_gp_targets = {}
    _best = {}
    async for t in db[EMP_TARGETS_COL].find({"month": month, "year": year}, {"_id": 0}):
        nm = t.get("employee_name") or t.get("employee_full_name")
        if not nm:
            continue
        ua = str(t.get("updated_at") or "")
        if nm not in _best or ua >= _best[nm]:
            _best[nm] = ua
            emp_gp_targets[nm] = float(t.get("gp_target_amount") or 0)

    branch_gp_targets = {}
    for p in facets["by_person"]:
        br = p["_id"]["branch"]
        branch_gp_targets[br] = branch_gp_targets.get(br, 0) + emp_gp_targets.get(p["_id"]["sp"], 0)

    # Build branch data — achievement = branch GP ÷ branch GP target
    branches = []
    for b in facets["by_branch"]:
        gp_target = round(branch_gp_targets.get(b["_id"], 0), 2)
        profit = round(b["profit"], 2)
        achievement = round((profit / gp_target * 100) if gp_target > 0 else 0, 1)
        branches.append({
            "branch": b["_id"],
            "sales": round(b["sales_amount"], 2),
            "net_amount": round(b["net_amount"], 2),
            "profit": profit,
            "gross_wt": round(b["gross_wt"], 3),
            "bills": len(b["invoices"]),
            "salespeople_count": len(b["salespeople"]),
            "target": gp_target,            # GP target (sum of staff GP targets)
            "achievement_pct": achievement  # GP-based
        })
    # Rank branches by GP achievement % (highest first)
    branches.sort(key=lambda x: x["achievement_pct"], reverse=True)

    # Build performers — achievement = person GP ÷ person GP target
    performers = []
    for p in facets["by_person"]:
        gp_target = round(emp_gp_targets.get(p["_id"]["sp"], 0), 2)
        profit = round(p["profit"], 2)
        achievement = round((profit / gp_target * 100) if gp_target > 0 else 0, 1)
        performers.append({
            "name": p["_id"]["sp"],
            "branch": p["_id"]["branch"],
            "sales": round(p["sales_amount"], 2),
            "profit": profit,
            "bills": len(p["invoices"]),
            "gross_wt": round(p["gross_wt"], 3),
            "target": gp_target,
            "achievement_pct": achievement
        })
    # Rank performers by GP achievement % (highest first); no-target (0%) fall last
    performers.sort(key=lambda x: x["achievement_pct"], reverse=True)

    # Overall
    overall = facets["overall"][0] if facets["overall"] else {}
    total_gp_target = round(sum(branch_gp_targets.values()), 2)
    total_sales = round(overall.get("sales_amount", 0), 2)
    total_profit = round(overall.get("profit", 0), 2)

    return {
        "month": month,
        "year": year,
        "month_name": MONTH_NAMES[month],
        "period": f"{MONTH_NAMES[month]} {year}",
        "overall": {
            "total_sales": total_sales,
            "total_net": round(overall.get("net_amount", 0), 2),
            "total_profit": total_profit,
            "total_gross_wt": round(overall.get("gross_wt", 0), 3),
            "total_bills": len(overall.get("invoices", [])),
            "total_target": total_gp_target,
            "achievement_pct": round((total_profit / total_gp_target * 100) if total_gp_target > 0 else 0, 1)
        },
        "branches": branches,
        "top_performers": performers[:10],
        "all_performers": performers
    }


async def generate_ai_summary(report_data: dict) -> str:
    """Generate AI executive summary using GPT-5.2."""
    if not EMERGENT_AVAILABLE or LlmChat is None:
        return ""

    try:
        import uuid as _uuid
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"report_{_uuid.uuid4()}",
            system_message="You are a business analyst for Nishka Jewellery, a luxury retail chain in UAE. Write concise, insightful executive summaries."
        ).with_model(*TEXT_MODEL)  # pt.460 — Claude Sonnet 5.5

        data_summary = json.dumps({
            "period": report_data["period"],
            "overall": report_data["overall"],
            "branches": report_data["branches"],
            "top_5": report_data["top_performers"][:5]
        }, indent=2)

        prompt = f"""Write a brief executive summary (3-4 paragraphs, ~150 words) for this monthly sales performance report.

DATA:
{data_summary}

Guidelines:
- Start with the headline achievement (total sales vs target)
- Highlight the best and worst performing branches
- Name the top 2-3 performers
- End with a forward-looking insight or recommendation
- Use AED currency. Be specific with numbers.
- Professional tone suitable for COO/MD review
- Do NOT use markdown formatting, write plain text with line breaks"""

        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        return response.strip()

    except Exception as e:
        logger.error(f"AI summary error: {e}")
        return ""


def build_report_html(report_data: dict, ai_summary: str = "", settings: dict = None) -> str:
    """Build the HTML email for the performance report."""
    s = settings or DEFAULT_SETTINGS
    d = report_data
    o = d["overall"]

    ach_color = '#2d6a4f' if o['achievement_pct'] >= 100 else '#e9c46a' if o['achievement_pct'] >= 80 else '#e76f51'

    html = f"""
    <div style="font-family:Arial,sans-serif;max-width:700px;margin:0 auto;background:#f8f9fa">
        <!-- Header -->
        <div style="background:linear-gradient(135deg,#1a1a2e,#16213e);color:#fff;padding:28px;text-align:center;border-radius:12px 12px 0 0">
            <h1 style="margin:0;font-size:22px;letter-spacing:0.5px">Nishka One</h1>
            <p style="margin:6px 0 0;opacity:0.8;font-size:14px">Monthly Sales Performance Report</p>
            <p style="margin:4px 0 0;font-size:18px;font-weight:700;color:#4FC3F7">{d['period']}</p>
        </div>

        <div style="background:#fff;padding:24px;border:1px solid #e0e0e0;border-top:none">

        <!-- Overall Summary -->
        <div style="display:flex;gap:12px;margin-bottom:20px;text-align:center">
            <div style="flex:1;background:#f0f9ff;padding:14px;border-radius:8px;border-left:4px solid #4361ee">
                <div style="font-size:10px;color:#888;text-transform:uppercase">Total Sales</div>
                <div style="font-size:18px;font-weight:800;color:#4361ee;margin-top:2px">AED {o['total_sales']:,.2f}</div>
            </div>
            <div style="flex:1;background:#f0fdf4;padding:14px;border-radius:8px;border-left:4px solid #2d6a4f">
                <div style="font-size:10px;color:#888;text-transform:uppercase">Profit</div>
                <div style="font-size:18px;font-weight:800;color:#2d6a4f;margin-top:2px">AED {o['total_profit']:,.2f}</div>
            </div>
            <div style="flex:1;background:#fffbeb;padding:14px;border-radius:8px;border-left:4px solid {ach_color}">
                <div style="font-size:10px;color:#888;text-transform:uppercase">Achievement</div>
                <div style="font-size:18px;font-weight:800;color:{ach_color};margin-top:2px">{o['achievement_pct']}%</div>
            </div>
            <div style="flex:1;background:#f8f8f8;padding:14px;border-radius:8px;border-left:4px solid #555">
                <div style="font-size:10px;color:#888;text-transform:uppercase">Bills</div>
                <div style="font-size:18px;font-weight:800;color:#333;margin-top:2px">{o['total_bills']:,}</div>
            </div>
        </div>"""

    # AI Summary
    if ai_summary and s.get("include_ai_summary", True):
        html += f"""
        <div style="background:#f8f5ff;border:1px solid #e0d4ff;border-radius:8px;padding:16px;margin-bottom:20px">
            <div style="font-size:11px;color:#7c3aed;font-weight:700;text-transform:uppercase;margin-bottom:6px">AI Executive Summary</div>
            <p style="margin:0;font-size:13px;color:#333;line-height:1.7">{ai_summary.replace(chr(10), '<br>')}</p>
        </div>"""

    # Branch Comparison
    if s.get("include_branch_comparison", True) and d["branches"]:
        html += """
        <h3 style="margin:20px 0 10px;font-size:15px;color:#1a1a2e;border-bottom:2px solid #1a1a2e;padding-bottom:6px">Branch Performance</h3>
        <table style="width:100%;border-collapse:collapse;font-size:12px">
        <thead><tr style="background:#1a1a2e;color:#fff">
            <th style="padding:8px;text-align:left">Branch</th>
            <th style="padding:8px;text-align:right">Sales (AED)</th>
            <th style="padding:8px;text-align:right">GP Target (AED)</th>
            <th style="padding:8px;text-align:center">GP Achievement</th>
            <th style="padding:8px;text-align:right">Profit (AED)</th>
            <th style="padding:8px;text-align:right">Gross Wt</th>
            <th style="padding:8px;text-align:center">Bills</th>
        </tr></thead><tbody>"""

        for i, b in enumerate(d["branches"]):
            bg = '#fff' if i % 2 == 0 else '#f8f9fa'
            ac = '#2d6a4f' if b['achievement_pct'] >= 100 else '#e9c46a' if b['achievement_pct'] >= 80 else '#e76f51'
            html += f"""<tr style="background:{bg}">
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;font-weight:600">{b['branch']}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:600">{b['sales']:,.2f}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">{b['target']:,.2f}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:center;color:{ac};font-weight:700">{b['achievement_pct']}%</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;color:{'#2d6a4f' if b['profit']>=0 else '#e76f51'}">{b['profit']:,.2f}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">{b['gross_wt']:,.3f} gm</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:center">{b['bills']}</td>
            </tr>"""

        html += "</tbody></table>"

    # Top Performers
    top_count = s.get("top_performers_count", 5)
    if s.get("include_top_performers", True) and d["top_performers"]:
        html += f"""
        <h3 style="margin:20px 0 10px;font-size:15px;color:#1a1a2e;border-bottom:2px solid #D4A017;padding-bottom:6px">Top {top_count} Performers</h3>
        <table style="width:100%;border-collapse:collapse;font-size:12px">
        <thead><tr style="background:#1a1a2e;color:#fff">
            <th style="padding:8px;text-align:center;width:40px">Rank</th>
            <th style="padding:8px;text-align:left">Salesperson</th>
            <th style="padding:8px;text-align:left">Branch</th>
            <th style="padding:8px;text-align:right">Sales (AED)</th>
            <th style="padding:8px;text-align:right">Profit (AED)</th>
            <th style="padding:8px;text-align:center">GP Achievement</th>
        </tr></thead><tbody>"""

        medals = ['', '#FFD700', '#C0C0C0', '#CD7F32']
        for i, p in enumerate(d["top_performers"][:top_count]):
            bg = '#fff' if i % 2 == 0 else '#f8f9fa'
            rank_style = f'color:{medals[i+1]};font-weight:800' if i < 3 else ''
            html += f"""<tr style="background:{bg}">
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:center;{rank_style}">#{i+1}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;font-weight:600">{p['name']}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;font-size:11px">{p['branch']}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right;font-weight:600">{p['sales']:,.2f}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:right">{p['profit']:,.2f}</td>
                <td style="padding:8px;border-bottom:1px solid #e0e0e0;text-align:center;font-weight:700">{p['achievement_pct']}%</td>
            </tr>"""

        html += "</tbody></table>"

    # Footer
    html += f"""
        <div style="margin-top:24px;padding-top:16px;border-top:1px solid #e0e0e0;text-align:center;color:#888;font-size:11px">
            <p>This report was automatically generated by <strong>Nishka One</strong></p>
            <p>Generated on {(datetime.utcnow() + timedelta(hours=4)).strftime('%d/%m/%Y %H:%M GST')}</p>
        </div>
        </div>
    </div>"""

    return html


# ============ ENDPOINTS ============

@router.post("/generate")
async def generate_and_send_report(
    month: int = Query(...),
    year: int = Query(...),
    send_email_flag: bool = Query(True, alias="send_email"),
    preview_only: bool = Query(False)
):
    """Generate monthly performance report. Optionally send via email."""
    # Get settings
    settings = await db[REPORT_SETTINGS_COL].find_one({}, {"_id": 0}) or DEFAULT_SETTINGS

    # Generate report data
    report_data = await generate_report_data(month, year)

    if not report_data["branches"]:
        raise HTTPException(status_code=404, detail=f"No sales data found for {MONTH_NAMES[month]} {year}")

    # Generate AI summary
    ai_summary = ""
    if settings.get("include_ai_summary", True):
        ai_summary = await generate_ai_summary(report_data)

    # Build HTML
    html = build_report_html(report_data, ai_summary, settings)

    if preview_only:
        return {
            "success": True,
            "html": html,
            "data": report_data,
            "ai_summary": ai_summary
        }

    # Send email
    if send_email_flag:
        from routes.email_service import send_email as _send_email

        recipients = settings.get("recipients", [])
        cc = settings.get("cc_recipients", [])

        if not recipients:
            return {
                "success": True,
                "message": "Report generated but no recipients configured. Set up recipients in Report Settings.",
                "html": html,
                "data": report_data,
                "ai_summary": ai_summary
            }

        subject = f"Nishka One - Sales Performance Report | {report_data['period']}"
        email_result = await _send_email(recipients, subject, html, cc)

        # Save to history
        await db[REPORT_HISTORY_COL].insert_one({
            "month": month,
            "year": year,
            "period": report_data["period"],
            "recipients": recipients,
            "cc": cc,
            "email_sent": email_result.get("success", False),
            "email_error": email_result.get("error"),
            "ai_summary": ai_summary,
            "overall": report_data["overall"],
            "generated_at": datetime.now(timezone.utc).isoformat()
        })

        return {
            "success": True,
            "message": f"Report generated and {'sent' if email_result['success'] else 'email failed: ' + email_result.get('error', '')}",
            "email_result": email_result,
            "html": html,
            "data": report_data,
            "ai_summary": ai_summary
        }

    return {
        "success": True,
        "message": "Report generated (email not requested)",
        "html": html,
        "data": report_data,
        "ai_summary": ai_summary
    }


@router.get("/history")
async def get_report_history(limit: int = 10):
    """Get report generation history."""
    reports = []
    async for doc in db[REPORT_HISTORY_COL].find({}, {"_id": 0}).sort("generated_at", -1).limit(limit):
        reports.append(doc)
    return {"reports": reports}
