"""
v213.54 — Release Notes PDF generator.

Generates a one-page leadership-ready summary of recent platform changes
so Chairman / MD / COO have a clean audit trail of what shipped (and
what to test) without digging through git logs.

Each release is hand-curated by the engineering team — see the
`RELEASES` constant at the top of this file. Adding a new release =
prepending one Python dict.

Output: A4 portrait PDF with:
  * Header (logo placeholder + report title + generated-on timestamp)
  * Per-release card: version · date · brief one-line headline,
    affected user groups, post-deploy test action items.
  * Footer (Nishka One · DD/MM/YYYY HH:MM GST).
"""
from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api/admin/release-notes", tags=["Admin / Release Notes"])


# ── Release manifest ────────────────────────────────────────────────
# Hand-curated by engineering. Newest first. Each release is a one-page
# block — keep `headline` ≤ 90 chars and `affects` to 2-4 short tokens.
RELEASES: list[dict] = [
    {
        "version": "v213.59",
        "date": "21/05/2026",
        "headline": "Rogue Excel profit values sanitised (44 rows worth -92M cleaned) + gold/diamond data-coverage warning.",
        "affects": ["All Users (analytics integrity)"],
        "tests": [
            "Monthly Trends — confirm no month shows wildly negative GP (e.g. -10.47M) anymore.",
            "GET /api/excel-upload/data-coverage → confirms gold + diamond date ranges, emits gap_warning if one is behind.",
        ],
    },
    {
        "version": "v213.58",
        "date": "21/05/2026",
        "headline": "Bulk Excel refresh endpoint — drop 9 months of Excels at once to hydrate stale category/sub_brand/collection columns across 27K rows.",
        "affects": ["SuperAdmin", "HR"],
        "tests": [
            "POST /api/excel-upload/upload-multi with up to 30 files at once → response surfaces per-file + totals (rows_parsed, new_rows_inserted, duplicates_skipped, metadata_refreshed).",
            "After bulk-upload of Sep 2025 → May 2026 Excels, Stock Velocity Radar 'By Category' should show real values (ANDRA / BOMBAY / CASTING / KOLKATA / etc.) instead of just GOLD JEWELLERY.",
        ],
    },
    {
        "version": "v213.57",
        "date": "21/05/2026",
        "headline": "Growth Projection (+X% MoM bulk apply) + Apply Branch Curve now visible to Directors too.",
        "affects": ["Director", "HR", "COO", "MD", "Chairman", "SuperAdmin"],
        "tests": [
            "Set Sales Targets → tap 'Growth Projection' → pick +15% → Preview → confirm per-branch ref vs suggested rows.",
            "Apply → review staged targets → Save Targets.",
            "As a Director, tap 'Apply Branch Curve' — confirm the button is visible (was HQ-only before).",
        ],
    },
    {
        "version": "v213.56",
        "date": "21/05/2026",
        "headline": "Apply Branch Curve — HR / HQ users can lift one branch's per-rank GP-target curve onto another in a single click.",
        "affects": ["HR", "SuperAdmin", "COO", "MD", "Chairman"],
        "tests": [
            "Set Sales Targets → tap 'Apply Branch Curve' → pick source=KARAMA, source-month=April → dest=MUSAFFAH → Preview → Apply.",
            "Confirm dest salespeople get the source's rank-N GP target staged into the edit buffer.",
            "Tap Save Targets — backend should accept the bulk write.",
        ],
    },
    {
        "version": "v213.55",
        "date": "21/05/2026",
        "headline": "HR can now edit sales targets across ALL branches (frontend branch-lock bypass).",
        "affects": ["HR"],
        "tests": [
            "Log in as HR (Jiji 110) → Set Sales Targets → confirm every row is EDITABLE (was 'VIEW ONLY' for all branches except HO).",
            "Tap 'Auto-fill N' → enter Smart Suggest values → 'Save Targets' should now activate.",
        ],
    },
    {
        "version": "v213.54",
        "date": "21/05/2026",
        "headline": "Leadership Release Notes PDF endpoint (one-page audit trail for Chairman / MD / COO).",
        "affects": ["Chairman", "MD", "COO", "SuperAdmin"],
        "tests": [
            "Open admin portal → Data hygiene tools → click 'Release Notes PDF' → confirm DD/MM/YYYY filename and a 5KB A4 PDF download.",
        ],
    },
    {
        "version": "v213.53",
        "date": "21/05/2026",
        "headline": "HR can now save sales targets end-to-end (closed the v213.52 frontend/backend mismatch).",
        "affects": ["HR", "Director"],
        "tests": [
            "Log in as HR → Set Sales Targets → enter a small test target → confirm SAVE returns 200 (was 403).",
        ],
    },
    {
        "version": "v213.52",
        "date": "21/05/2026",
        "headline": "DD/MM/YYYY frozen across all user-facing emissions (PDFs, emails, footers) + HR access on Set Sales Targets.",
        "affects": ["All Users", "HR"],
        "tests": [
            "Generate Top Salespeople PDF — confirm Window cell reads DD/MM/YYYY (was ISO).",
            "HR clicks Set Sales Targets — confirm no 'Access Restricted' wall.",
        ],
    },
    {
        "version": "v213.51",
        "date": "21/05/2026",
        "headline": "Sales report polish — HO excluded from sales, TOP BRANCH ranks by GP, employee names trimmed to 2 words.",
        "affects": ["Director", "COO", "Chairman"],
        "tests": [
            "Regenerate Sales PDF — TOP BRANCH chip now shows top-by-GP (not turnover).",
            "Target vs Actual list — names show first 2 words, no '(GP)' suffix.",
        ],
    },
    {
        "version": "v213.50",
        "date": "21/05/2026",
        "headline": "HR role granted global branch view (head-office function — sees performance across every branch).",
        "affects": ["HR"],
        "tests": [
            "HR opens Performance Review — should see salespeople from all branches (was 0).",
        ],
    },
    {
        "version": "v213.49",
        "date": "21/05/2026",
        "headline": "Download PDF/Excel + Email buttons restored on Turnover Breakdown modal for every leadership role.",
        "affects": ["Director", "COO", "MD", "HR", "HOD"],
        "tests": [
            "Open Turnover Breakdown modal as a Director — confirm 4 buttons (Download PDF / Excel / Email PDF / Email Excel) render.",
        ],
    },
    {
        "version": "v213.48",
        "date": "20/05/2026",
        "headline": "Sales Excel data-quality: dedup-with-refresh, employee dedup by Emirates ID, UAE date format in upload response.",
        "affects": ["SuperAdmin", "Director"],
        "tests": [
            "Re-upload the latest Gold Excel — confirm 'metadata_refreshed' > 0 in response.",
            "Stock Velocity Radar 'By Category' now shows real values (ANDRA / BOMBAY / CASTING / etc.), not just 'GOLD JEWELLERY'.",
        ],
    },
    {
        "version": "v213.47",
        "date": "20/05/2026",
        "headline": "Mobile sales sub-tiles surfaced in backend Permission Center + 007 granted superadmin-equivalent module access.",
        "affects": ["SuperAdmin", "Permission Center admins"],
        "tests": [
            "Open Permission Center → Sales Dashboard row should expand to show 7 sub-tiles.",
            "Employee 007 should see all 29 modules unlocked.",
        ],
    },
    {
        "version": "v213.46",
        "date": "20/05/2026",
        "headline": "Target-data hygiene — ghost cleanup, employee_id backfill, Dubai GST timestamp display, portal admin tools.",
        "affects": ["SuperAdmin"],
        "tests": [
            "Admin Portal → Upload Targets → confirm Last Update pill shows 'DD/MM/YYYY, HH:MM GST'.",
            "Click 'Clean ghost test rows' — confirm response shows count of deletions.",
        ],
    },
]


def _generate_release_notes_pdf(releases: list[dict]) -> bytes:
    """Render the release-notes PDF using ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle(
        "h1", parent=styles["Heading1"], fontSize=18, leading=22,
        textColor=colors.HexColor("#0F172A"), spaceAfter=4,
    )
    sub = ParagraphStyle(
        "sub", parent=styles["BodyText"], fontSize=9,
        textColor=colors.HexColor("#475569"), spaceAfter=8,
    )
    ver_style = ParagraphStyle(
        "ver", parent=styles["BodyText"], fontSize=10,
        textColor=colors.HexColor("#0F172A"), spaceAfter=0,
        fontName="Helvetica-Bold",
    )
    head_style = ParagraphStyle(
        "head", parent=styles["BodyText"], fontSize=9, leading=11,
        textColor=colors.HexColor("#1E293B"), spaceAfter=2,
    )
    affects_style = ParagraphStyle(
        "aff", parent=styles["BodyText"], fontSize=8,
        textColor=colors.HexColor("#0E7490"), spaceAfter=2,
    )
    test_style = ParagraphStyle(
        "test", parent=styles["BodyText"], fontSize=8, leading=10,
        textColor=colors.HexColor("#475569"), spaceAfter=1,
        leftIndent=8,
    )
    foot_style = ParagraphStyle(
        "foot", parent=styles["BodyText"], fontSize=7,
        textColor=colors.HexColor("#94A3B8"), alignment=1,
    )

    story = []
    now_gst = datetime.now(timezone.utc) + timedelta(hours=4)
    story.append(Paragraph("Nishka One — Release Notes", h1))
    story.append(Paragraph(
        f"Leadership briefing · Generated {now_gst.strftime('%d/%m/%Y %H:%M')} GST · "
        f"{len(releases)} releases ready for production deploy",
        sub,
    ))
    story.append(Spacer(1, 4 * mm))

    for r in releases:
        # Each release renders as a 2-column "card" — left = version pill,
        # right = headline + affects + tests.
        version_cell = Paragraph(
            f"<b>{r['version']}</b><br/><font size=7 color='#64748B'>{r['date']}</font>",
            ver_style,
        )
        affects_str = " · ".join(r.get("affects", [])) or "—"
        tests_html = "".join(
            f"<para>• {t}</para>" for t in r.get("tests", [])
        ) or "<para>—</para>"
        body_cell_parts = [
            Paragraph(f"<b>{r['headline']}</b>", head_style),
            Paragraph(f"<i>Affects:</i> {affects_str}", affects_style),
        ]
        for t in r.get("tests", []):
            body_cell_parts.append(Paragraph(f"• {t}", test_style))

        tbl = Table(
            [[version_cell, body_cell_parts]],
            colWidths=[28 * mm, None],
            hAlign="LEFT",
        )
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
            ("BACKGROUND", (1, 0), (1, -1), colors.white),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ]))
        story.append(tbl)
        story.append(Spacer(1, 2 * mm))

    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(
        f"Nishka One Performance Management Platform · v2.0 · "
        f"Generated {now_gst.strftime('%d/%m/%Y %H:%M')} GST",
        foot_style,
    ))

    doc.build(story)
    pdf_bytes = buf.getvalue()
    buf.close()
    return pdf_bytes


@router.get("/pdf")
async def get_release_notes_pdf(
    limit: int = Query(8, ge=1, le=20, description="Number of recent releases to include"),
    employee_id: str = Query("superadmin", description="Caller's employee_id for audit"),
):
    """Download a one-page leadership-ready release-notes PDF.

    Curated manifest lives in `RELEASES` at the top of this module — the
    engineering team prepends a new entry each time a release ships.
    """
    if not RELEASES:
        raise HTTPException(status_code=404, detail="No releases configured")
    selected = RELEASES[:limit]
    pdf_bytes = _generate_release_notes_pdf(selected)
    now_gst = datetime.now(timezone.utc) + timedelta(hours=4)
    fname = f"NishkaOne_ReleaseNotes_{now_gst.strftime('%d-%m-%Y')}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get("/manifest")
async def get_release_notes_manifest():
    """Read-only JSON view of the release manifest — useful for the
    portal admin UI to render a HTML changelog without downloading PDF."""
    return {"count": len(RELEASES), "releases": RELEASES}
