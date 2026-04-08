"""Analytics PDF Report Generator"""
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from datetime import datetime, timedelta
from database import db
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
import io

router = APIRouter(prefix="/api/analytics", tags=["Analytics PDF"])

UAE_OFFSET = timedelta(hours=4)
PRIMARY = HexColor('#8B1A32')
GOLD = HexColor('#D4AF37')
DARK = HexColor('#1a1a2e')
GRAY = HexColor('#6B7280')
WHITE = HexColor('#FFFFFF')
LIGHT_BG = HexColor('#FDF2F4')


def _fmt_date():
    return (datetime.utcnow() + UAE_OFFSET).strftime("%d/%m/%Y %I:%M %p")


@router.get("/export-pdf")
async def export_analytics_pdf():
    """Generate a PDF report of the analytics dashboard."""

    # Fetch the same data as the dashboard endpoint
    total_employees = await db.users.count_documents({"is_active": {"$ne": False}})
    branches = await db.users.distinct("branch", {"is_active": {"$ne": False}})
    total_branches = len([b for b in branches if b])
    total_tasks = await db.tasks.count_documents({})
    total_tickets = await db.tickets.count_documents({})
    total_crm_leads = await db.crm_leads.count_documents({})
    total_forms = await db.form_templates.count_documents({})

    # Task stats
    task_statuses = ["created", "accepted", "in_progress", "under_review", "approved", "rejected", "cancelled"]
    by_status = {}
    for st in task_statuses:
        by_status[st] = await db.tasks.count_documents({"status": st})
    approved = by_status.get("approved", 0)
    completion_rate = round((approved / total_tasks * 100)) if total_tasks else 0
    today = (datetime.utcnow() + UAE_OFFSET).strftime("%Y-%m-%d")
    overdue = await db.tasks.count_documents({
        "due_date": {"$lt": today, "$ne": None},
        "status": {"$nin": ["approved", "cancelled"]}
    })

    # CRM stats
    crm_stages = ["new", "contacted", "qualified", "proposal", "negotiation", "won", "lost"]
    crm_by_stage = {}
    for s in crm_stages:
        crm_by_stage[s] = await db.crm_leads.count_documents({"stage": s})
    won = crm_by_stage.get("won", 0)
    lost = crm_by_stage.get("lost", 0)
    conv_rate = round(won / (won + lost) * 100) if (won + lost) else 0

    # Ticket stats
    open_tickets = await db.tickets.count_documents({"status": {"$in": ["open", "in_progress", "assigned"]}})
    resolved_tickets = await db.tickets.count_documents({"status": {"$in": ["resolved", "closed"]}})

    # Branch rankings
    branch_data = []
    for br in branches:
        if not br:
            continue
        t_total = await db.tasks.count_documents({"branch": br})
        t_approved = await db.tasks.count_documents({"branch": br, "status": "approved"})
        l_total = await db.crm_leads.count_documents({"branch": br.upper()})
        l_won = await db.crm_leads.count_documents({"branch": br.upper(), "stage": "won"})
        score = round(((t_approved / t_total * 60) if t_total else 0) + ((l_won / l_total * 40) if l_total else 0))
        branch_data.append({"name": br, "tasks": f"{t_approved}/{t_total}", "leads": f"{l_won}/{l_total}", "score": score})
    branch_data.sort(key=lambda x: x["score"], reverse=True)

    # ── Build PDF ──
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20*mm, rightMargin=20*mm, topMargin=20*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    elements = []

    title_style = ParagraphStyle('Title', parent=styles['Title'], fontSize=20, textColor=PRIMARY,
                                  spaceAfter=4, fontName='Helvetica-Bold')
    subtitle_style = ParagraphStyle('Sub', parent=styles['Normal'], fontSize=10, textColor=GRAY, spaceAfter=12)
    heading_style = ParagraphStyle('H2', parent=styles['Heading2'], fontSize=14, textColor=PRIMARY,
                                    spaceBefore=14, spaceAfter=6, fontName='Helvetica-Bold')
    body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=10, textColor=DARK, spaceAfter=4)

    # Header
    elements.append(Paragraph("Nishka One - Analytics Report", title_style))
    elements.append(Paragraph(f"Generated: {_fmt_date()} (UAE Time)", subtitle_style))
    elements.append(Spacer(1, 4*mm))

    # Overview
    elements.append(Paragraph("Overview", heading_style))
    overview_data = [
        ["Employees", "Branches", "Tasks", "Tickets", "CRM Leads", "Forms"],
        [str(total_employees), str(total_branches), str(total_tasks), str(total_tickets), str(total_crm_leads), str(total_forms)],
    ]
    t = Table(overview_data, colWidths=[28*mm]*6)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), LIGHT_BG),
        ('TEXTCOLOR', (0, 0), (-1, 0), PRIMARY),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, 1), 16),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#E5E7EB')),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 4*mm))

    # Task Analytics
    elements.append(Paragraph("Task Analytics", heading_style))
    elements.append(Paragraph(f"Completion Rate: <b>{completion_rate}%</b> | Overdue: <b>{overdue}</b> | Total: <b>{total_tasks}</b>", body_style))
    task_table_data = [["Status", "Count"]]
    for st, count in by_status.items():
        if count > 0:
            task_table_data.append([st.replace("_", " ").title(), str(count)])
    if len(task_table_data) > 1:
        t2 = Table(task_table_data, colWidths=[60*mm, 30*mm])
        t2.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), PRIMARY),
            ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (1, 0), (1, -1), 'CENTER'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#E5E7EB')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ]))
        elements.append(t2)
    elements.append(Spacer(1, 4*mm))

    # CRM Pipeline
    elements.append(Paragraph("CRM Pipeline", heading_style))
    elements.append(Paragraph(f"Conversion Rate: <b>{conv_rate}%</b> | Total Leads: <b>{total_crm_leads}</b>", body_style))
    crm_table_data = [["Stage", "Count"]]
    for st, count in crm_by_stage.items():
        if count > 0:
            crm_table_data.append([st.title(), str(count)])
    if len(crm_table_data) > 1:
        t3 = Table(crm_table_data, colWidths=[60*mm, 30*mm])
        t3.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), GOLD),
            ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (1, 0), (1, -1), 'CENTER'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#E5E7EB')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ]))
        elements.append(t3)
    elements.append(Spacer(1, 4*mm))

    # Helpdesk
    elements.append(Paragraph("Helpdesk Summary", heading_style))
    elements.append(Paragraph(f"Total: <b>{total_tickets}</b> | Open: <b>{open_tickets}</b> | Resolved: <b>{resolved_tickets}</b>", body_style))
    elements.append(Spacer(1, 4*mm))

    # Branch Rankings
    elements.append(Paragraph("Branch Rankings", heading_style))
    br_table_data = [["Rank", "Branch", "Tasks (Done/Total)", "Leads (Won/Total)", "Score"]]
    for i, br in enumerate(branch_data[:10]):
        br_table_data.append([str(i + 1), br["name"], br["tasks"], br["leads"], str(br["score"])])
    if len(br_table_data) > 1:
        t4 = Table(br_table_data, colWidths=[12*mm, 45*mm, 35*mm, 35*mm, 20*mm])
        t4.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), PRIMARY),
            ('TEXTCOLOR', (0, 0), (-1, 0), WHITE),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#E5E7EB')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ]))
        elements.append(t4)

    # Footer
    elements.append(Spacer(1, 10*mm))
    footer_style = ParagraphStyle('Footer', parent=styles['Normal'], fontSize=8, textColor=GRAY, alignment=TA_CENTER)
    elements.append(Paragraph("Nishka One - Seamless Operations & Workforce Engine - Confidential", footer_style))

    doc.build(elements)
    buf.seek(0)

    filename = f"Nishka_Analytics_{(datetime.utcnow() + UAE_OFFSET).strftime('%d%m%Y')}.pdf"
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
