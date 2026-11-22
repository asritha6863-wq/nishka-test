"""
PDF Generator — builds the Sales Report PDF.

Extracted (verbatim) from `routes/sales_dashboard.py` lines 5743-7338
in the v213.34 refactor. The function is otherwise untouched, with
just two changes:
  1. `ARTICLE_LABELS` is lazy-imported inside the function (avoids a
     circular import between `routes.sales_dashboard` and this module).
  2. The module owns its own `logger` (was previously sharing the
     `routes.sales_dashboard` logger). Both write into the same
     supervisor stream so behaviour is identical.

The matching `_fmt(n)` helper lives in this module too so the
report-building code is self-contained.
"""
import io
import logging
from datetime import datetime, timezone, timedelta
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)


# ─────────────────────────────── pt.429 — auto-fit table cells ───────────────────────────────
# Every table in the report goes through `Table` below. At layout time a single-token cell (a number, a
# percentage, a code, one word) that would wrap inside its column is shrunk (down to 6 pt) and, if it still
# does not fit, compacted (43,578,431.35 → 43.58M) or ellipsised — instead of spilling onto a second line.
# Multi-word text and deliberately multi-line headers keep wrapping as designed.
import os as _os_mod
import re as _re
from decimal import Decimal as _Dec, ROUND_HALF_UP as _HALF_UP
from xml.sax.saxutils import escape as _xml_escape
from reportlab.platypus import Table as _RLTable
from reportlab.platypus.tables import CellStyle as _CellStyle
from reportlab.pdfbase.pdfmetrics import stringWidth as _sw

_FIT_MIN = 6.0

# pt.430 — "(AED)" in any table header / label is swapped for the official Dirham glyph, coloured like the
# cell's text (white glyph on the dark header band, black on light rows). Done once, globally, in Table.wrap.
_AED_TAG = "(AED)"
_IMG_DIR = _os_mod.path.abspath(_os_mod.path.join(_os_mod.path.dirname(__file__), "..", "static", "img"))
_DIRHAM_DARK = _os_mod.path.join(_IMG_DIR, "dirham_inline.png")
_DIRHAM_LIGHT = _os_mod.path.join(_IMG_DIR, "dirham_inline_white.png")
_HAS_AED_GLYPH = _os_mod.path.exists(_DIRHAM_DARK) and _os_mod.path.exists(_DIRHAM_LIGHT)
_ALIGN_MAP = {"LEFT": 0, "CENTER": 1, "CENTRE": 1, "RIGHT": 2, "DECIMAL": 2}


def _dirham_img(size: float, color) -> str:
    lum = 0.299 * getattr(color, "red", 0) + 0.587 * getattr(color, "green", 0) + 0.114 * getattr(color, "blue", 0)
    h = round(size * 0.70, 2)
    return f'<img src="{_DIRHAM_LIGHT if lum > 0.6 else _DIRHAM_DARK}" width="{round(h * 1.153, 2)}" height="{h}" valign="baseline"/>'


def _metal_wt_cell(total_wt, silver_wt, style, unit: str = " gm"):
    """pt.466 — weight cell with silver (SJW/SA/SCSB) kept OUT of the gold/studded grams:
    '1,514.1 gm' · '1,514.1 gm<br/>+ 20.0 gm Ag' · '152.6 gm (Ag)' when the row is silver only."""
    from reportlab.platypus import Paragraph as _P
    total = float(total_wt or 0)
    silver = float(silver_wt or 0)
    metal = max(total - silver, 0.0)
    if silver <= 0:
        return _P(f"{total:,.1f}{unit}", style)
    if metal <= 0.05:
        return _P(f"{silver:,.1f}{unit} (Ag)", style)
    return _P(f"{metal:,.1f}{unit}<br/><font size=6 color='#64748B'>+ {silver:,.1f}{unit} Ag</font>", style)


_DIRHAM_FLAT = []


def _dirham_flat():
    """Glyph flattened on white (PIL RGB) for `reportlab.graphics.shapes.Image` — Drawings use inline images, which drop the alpha channel."""
    if not _DIRHAM_FLAT:
        try:
            from PIL import Image as _PIL
            im = _PIL.open(_DIRHAM_DARK).convert("RGBA")
            _DIRHAM_FLAT.append(_PIL.alpha_composite(_PIL.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB"))
        except Exception as e:  # noqa: BLE001
            logger.warning("[pdf] dirham glyph for charts unavailable: %s", e)
            _DIRHAM_FLAT.append(None)
    return _DIRHAM_FLAT[0]


def _has_aed(val) -> bool:
    if isinstance(val, str):
        return _AED_TAG in val
    return val.__class__.__name__ == "Paragraph" and bool(_AED_ANY_RX.search(getattr(val, "text", None) or ""))


_AED_NUM_RX = _re.compile(r"\bAED\s+(?=[\d])")
_AED_ANY_RX = _re.compile(r"\(AED\)|\bAED\s+[\d]")
_FONT_RX = _re.compile(r"<font([^>]*)>|</font>", _re.I)


def _aed_prose(markup: str, size: float, color) -> str:
    """pt.431 — "… (AED 12,715)" / "DTD AED 1,234 vs …" inside notes and sentences → glyph + amount, sized and coloured
    like the enclosing <font size= color=> run (so a 6 pt amber note gets a 6 pt amber glyph)."""
    from reportlab.lib import colors as _colors
    out, pos, stack = [], 0, []
    for m in _AED_NUM_RX.finditer(markup):
        for f in _FONT_RX.finditer(markup, pos, m.start()):
            if f.group(0).startswith("</"):
                if stack:
                    stack.pop()
            else:
                attrs = f.group(1) or ""
                sz = _re.search(r"size\s*=\s*[\"']?([\d.]+)", attrs, _re.I)
                col = _re.search(r"color\s*=\s*[\"']?([#\w]+)", attrs, _re.I)
                prev = stack[-1] if stack else (size, color)
                try:
                    c = _colors.toColor(col.group(1)) if col else prev[1]
                except Exception:  # noqa: BLE001
                    c = prev[1]
                stack.append((float(sz.group(1)) if sz else prev[0], c))
        sz, col = stack[-1] if stack else (size, color)
        out.append(markup[pos:m.start()])
        out.append(_dirham_img(sz, col) + "&nbsp;")
        pos = m.end()
    out.append(markup[pos:])
    return "".join(out)


def _aed_line(markup: str, size: float, color, font: str, avail) -> str:
    """"Sales Net (AED)" → "Sales Net <glyph>"; when the column is too tight the glyph rides with the last word
    ("Making<br/>Amt. <glyph>") instead of being orphaned on its own line (ReportLab may break on either side of an image)."""
    glyph = _dirham_img(size, color)
    body = markup.rstrip()
    if not body.endswith(_AED_TAG):
        return markup.replace(_AED_TAG, glyph)
    head = body[: -len(_AED_TAG)].rstrip()
    line = f"{head} {glyph}"
    if avail is None or "<" in head or _fit_text_width(line, font, size) <= avail - 1:
        return line
    parts = head.rsplit(" ", 1)
    if len(parts) == 2 and _fit_text_width(f"{parts[1]} {glyph}", font, size) <= avail - 1:
        return f"{parts[0]}<br/>{parts[1]} {glyph}"
    return line


def _aed_cell(val, cs, avail=None):
    """String / Paragraph cell containing "(AED)" → Paragraph with the Dirham glyph, keeping the cell's font, size, colour and alignment."""
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import ParagraphStyle
    if isinstance(val, str):
        size = float(cs.fontsize)
        leading = float(cs.leading or 0)
        if leading < size * 1.1:
            leading = size * 1.2
        st = ParagraphStyle("aedHdr", fontName=cs.fontname, fontSize=size, leading=leading, textColor=cs.color,
                            alignment=_ALIGN_MAP.get(str(cs.alignment).upper(), 0))
        markup = "<br/>".join(_aed_line(_xml_escape(ln), size, cs.color, cs.fontname, avail) for ln in val.split("\n"))
        return Paragraph(markup, st)
    st = val.style
    markup = _aed_line(val.text, float(st.fontSize), st.textColor, st.fontName, avail) if _AED_TAG in val.text else val.text
    return Paragraph(_aed_prose(markup, float(st.fontSize), st.textColor), st)
_NUMERIC_RX = _re.compile(r"^[▲▼△▽+\-−]?\s*[\d][\d,]*(\.\d+)?\s*%?$")
_IMG_RX = _re.compile(r'<img[^>]*width="?([\d.]+)"?[^>]*>', _re.I)
_TAG_RX = _re.compile(r"<[^>]+>")


def _fit_compact(plain: str) -> str:
    """43,578,431.35 → 43.58M · 1,877,387 → 1.88M · 634,296 → 634K; sign / arrow / % preserved."""
    m = _re.match(r"^([▲▼△▽+\-−]?\s*)([\d][\d,]*(?:\.\d+)?)(\s*%?)$", plain.strip())
    if not m:
        return plain
    lead, num, tail = m.groups()
    try:
        v = float(num.replace(",", ""))
    except ValueError:
        return plain
    if abs(v) >= 1_000_000:
        body = f"{v / 1_000_000:.2f}M"
    elif abs(v) >= 10_000:
        body = f"{v / 1_000:.0f}K"
    elif abs(v) >= 1_000:
        body = f"{v / 1_000:.1f}K"
    else:
        body = f"{v:.0f}" if "." in num else num
    return f"{lead}{body}{tail}".replace("  ", " ")


def _fit_text_width(markup: str, font: str, size: float) -> float:
    plain = _TAG_RX.sub("", markup).replace("&nbsp;", " ").replace("&amp;", "&").replace("&gt;", ">").replace("&lt;", "<")
    w = _sw(plain, font, size)
    for im in _IMG_RX.findall(markup):
        try:
            w += float(im)
        except ValueError:
            pass
    return w


def _fit_wrappable(plain: str) -> bool:
    """True when the text may wrap: anything with a space that is not a signed / arrowed number (headers, names, notes)."""
    t = plain.strip()
    return "\n" in t or (" " in t and not _NUMERIC_RX.match(t))


class Table(_RLTable):
    _fitted = False
    _scale = 1.0

    def scale_to(self, avail_w: float, max_scale: float = 1.45):
        """pt.431 — widen the table to the (landscape) frame: column widths ×s, fonts ×min(s, 1.3). Applied once, in wrap()."""
        total = sum(float(w) for w in (self._argW or []) if w)
        if total > 0:
            self._scale = max(1.0, min(max_scale, avail_w / total))
        return self

    def wrap(self, availWidth, availHeight):
        if not self._fitted:
            self._fitted = True
            try:
                if self._scale > 1.0:
                    self._apply_scale()
                self._autofit()
            except Exception as e:  # noqa: BLE001 — never let the fitter break a report
                logger.warning("[pdf-fit] autofit skipped: %s", e)
        return super().wrap(availWidth, availHeight)

    def _apply_scale(self):
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import Paragraph
        s, fs = self._scale, min(self._scale, 1.3)
        self._argW = [w * s if w else w for w in self._argW]
        self._colWidths = list(self._argW)
        if self._argH:
            self._argH = [h * s if isinstance(h, (int, float)) else h for h in self._argH]
            self._rowHeights = list(self._argH)
        for r, row in enumerate(self._cellvalues):
            for c, val in enumerate(row):
                cs = self._cellStyles[r][c]
                cs.fontsize, cs.leading = float(cs.fontsize) * fs, float(cs.leading or cs.fontsize * 1.2) * fs
                if val.__class__.__name__ == "Paragraph" and isinstance(getattr(val, "text", None), str):
                    st = val.style
                    ns = ParagraphStyle(f"{st.name}_ls", parent=st, fontSize=float(st.fontSize) * fs, leading=float(st.leading) * fs)
                    self._cellvalues[r][c] = Paragraph(_re.sub(r'(<font[^>]*\bsize\s*=\s*["\']?)([\d.]+)', lambda m: f"{m.group(1)}{float(m.group(2)) * fs:.1f}", val.text), ns)

    def _autofit(self):
        widths = self._colWidths or []
        spanned = set()
        for cmd in self._spanCmds:
            (c0, r0), (c1, r1) = cmd[1], cmd[2]
            for r in range(r0, r1 + 1):
                for c in range(c0, c1 + 1):
                    spanned.add((r, c))
        for r, row in enumerate(self._cellvalues):
            for c, val in enumerate(row):
                cs = self._cellStyles[r][c]
                fit_ok = c < len(widths) and widths[c] is not None and (r, c) not in spanned
                avail = (float(widths[c]) - float(getattr(cs, "leftPadding", 6)) - float(getattr(cs, "rightPadding", 6))) if fit_ok else None
                if _HAS_AED_GLYPH and _has_aed(val):
                    val = _aed_cell(val, cs, avail)
                    self._cellvalues[r][c] = val
                if not fit_ok or avail <= 4:
                    continue
                if isinstance(val, str):
                    self._fit_string(r, c, val, cs, avail)
                elif val.__class__.__name__ == "Paragraph":
                    self._fit_paragraph(r, c, val, avail)

    def _fit_string(self, r, c, text, cs, avail):
        if _fit_wrappable(text) or not text.strip():
            return
        font, size = cs.fontname, float(cs.fontsize)
        need = _sw(text, font, size)
        if need <= avail:
            return
        new = max(_FIT_MIN, size * avail / need * 0.97)
        if _sw(text, font, new) > avail:
            text = _fit_compact(text) if _NUMERIC_RX.match(text.strip()) else _fit_ellipsis(text, font, new, avail)
            self._cellvalues[r][c] = text
        ncs = _CellStyle(f"fit({r},{c})", cs)
        ncs.fontsize, ncs.leading = new, new * 1.2
        self._cellStyles[r][c] = ncs

    def _fit_paragraph(self, r, c, para, avail):
        markup = getattr(para, "text", None)
        if not isinstance(markup, str) or "<br" in markup.lower():
            return
        plain = _TAG_RX.sub("", markup).replace("&nbsp;", " ")
        if _fit_wrappable(plain) or not plain.strip():
            return
        st = para.style
        font, size = st.fontName, float(st.fontSize)
        need = _fit_text_width(markup, font, size)
        if need <= avail:
            return
        new = max(_FIT_MIN, size * avail / need * 0.97)
        if _fit_text_width(markup, font, new) > avail:
            if _NUMERIC_RX.match(plain.strip()):
                markup = _re.sub(r"[▲▼△▽+\-−]?\s*[\d][\d,]*(\.\d+)?\s*%?(?=(<[^>]+>)*$)", lambda m: _fit_compact(m.group(0)), markup, count=1)
            else:
                markup = _fit_ellipsis(plain, font, new, avail)
        from reportlab.lib.styles import ParagraphStyle
        ns = ParagraphStyle(f"{st.name}_fit", parent=st, fontSize=new, leading=max(new * 1.15, new + 1))
        from reportlab.platypus import Paragraph
        self._cellvalues[r][c] = Paragraph(markup, ns)


def _fit_ellipsis(text: str, font: str, size: float, avail: float) -> str:
    t = text.strip()
    while len(t) > 2 and _sw(t + "…", font, size) > avail:
        t = t[:-1]
    return t + "…" if t != text.strip() else t


_LANDSCAPE_MIN_COLS = 9
_LANDSCAPE_W = 842 - 2 * 15 * 2.83465 - 12  # landscape A4 minus 15 mm margins and the frame's 6 pt paddings


def _landscape(flowables: list, avail_w: float) -> list:
    """pt.431 — a section with the widest tables (≥ 9 columns) goes on its own landscape page(s); every table in it is widened to the frame."""
    from reportlab.platypus import NextPageTemplate, PageBreak

    def _scale(f):
        if isinstance(f, Table):
            f.scale_to(avail_w)
        for sub in getattr(f, "_content", None) or []:
            _scale(sub)
    for f in flowables:
        _scale(f)
    return [NextPageTemplate("landscape"), PageBreak(), *flowables, NextPageTemplate("portrait"), PageBreak()]



def _fmt(n):
    """Format number for reports - full comma-separated numbers for clarity"""
    if not n and n != 0:
        return "0"
    if abs(n) >= 1:
        return f"{n:,.2f}"
    return f"{n:,.2f}"


def _fmt_pdf(n):
    """pt.430 — PDF only: whole dirhams, half-up (6,661,021.54 → 6,661,022 · 2.50 → 3). Excel keeps `_fmt` (2 dp)."""
    if not n and n != 0:
        return "0"
    try:
        q = _Dec(str(n)).quantize(_Dec("1"), rounding=_HALF_UP)
    except Exception:  # noqa: BLE001
        return _fmt(n)
    if q == 0:
        q = _Dec(0)
    return f"{q:,}"


def _gmd_trend_spark(values: list):
    """Tiny 60x16pt sparkline (polyline + end marker + direction glyph) for a
    4-week Making%/GP% trend. Pure + self-contained so BOTH the Gold-Making-
    Discount and the Slow-Pace sections can reuse it.

    v213.232: hoisted to MODULE scope. It was previously a nested `def` inside the
    (conditional) Gold-Making-Discount block, which made `_gmd_trend_spark` a
    function-local name of `_generate_pdf`; when that block was skipped, the
    Slow-Pace section hit `UnboundLocalError` and was silently dropped from the PDF.
    """
    try:
        from reportlab.lib import colors
        from reportlab.graphics.shapes import Drawing, PolyLine, Circle, String as _S
        clean = [v for v in values if isinstance(v, (int, float))]
        if len(clean) < 2:
            return ""  # not enough data — empty cell
        # Replace None with previous-or-first to keep line continuous
        filled = []
        last = clean[0]
        for v in values:
            if isinstance(v, (int, float)):
                last = v
            filled.append(last)
        n = len(filled)
        w, h = 60, 16
        d = Drawing(w, h)
        vmin, vmax = min(filled), max(filled)
        rng = (vmax - vmin) or 1.0
        pad_x, pad_y = 4, 3
        plot_w, plot_h = w - 2 * pad_x, h - 2 * pad_y
        pts = []
        for i, v in enumerate(filled):
            x = pad_x + (i * plot_w / (n - 1))
            y = pad_y + ((v - vmin) / rng) * plot_h
            pts.extend([x, y])
        delta = filled[-1] - filled[0]
        line_col = (colors.HexColor("#15803D") if delta > 0
                    else (colors.HexColor("#B91C1C") if delta < 0
                          else colors.HexColor("#6B7280")))
        d.add(PolyLine(pts, strokeColor=line_col, strokeWidth=1.2))
        d.add(Circle(pts[-2], pts[-1], 1.4,
                     fillColor=line_col, strokeColor=line_col))
        arrow = "+" if delta > 0.3 else ("v" if delta < -0.3 else "=")
        d.add(_S(w - 1, pad_y - 1, arrow,
                 textAnchor="end", fontName="Helvetica-Bold",
                 fontSize=7, fillColor=line_col))
        return d
    except Exception:
        return ""




def _cross_branch_note(sp: dict, size: int = 6) -> str:
    """v213.232 — inline "also rang: N @ BRANCH (AED X)" suffix (ReportLab markup)
    for a seller who rang bills OUTSIDE their current home branch during the
    report period. Returns "" (no note) when there is no cross-branch activity,
    so a clean month shows nothing. Expects sp["cross_branch"] = list of
    {branch, bills, amount}."""
    xb = sp.get("cross_branch") or []
    if not xb:
        return ""
    txt = ", ".join(
        f"{c.get('bills', 0)} @ {c.get('branch', '')} (AED {c.get('amount', 0):,.0f})"
        for c in xb
    )
    return f"<br/><font size={size} color='#B45309'>also rang: {txt}</font>"



def _gold_gp_pct_value(v: dict):
    if not isinstance(v, dict):
        return None
    p = v.get("gp_pct")
    if p is None:
        net = v.get("net_amount") or 0
        tp = v.get("total_profit")
        if tp is None:
            tp = (v.get("making_profit") or 0) + (v.get("stone_profit") or 0)
        p = (tp / net * 100) if net > 0 else 0
    return p


def _gold_gp_tier_legend() -> str:
    """One-line legend for the Gold GP % colours (per-karat floors from Settings)."""
    from helpers.gold_gp_tiers import get_gold_gp_tiers
    tiers = get_gold_gp_tiers()
    order = sorted(tiers, key=lambda k: -int(k[:-1]) if k[:-1].isdigit() else 0)
    parts = [f"{k} <font color='#15803D'>&gt;= {tiers[k]['green']:g}%</font> / <font color='#B45309'>&gt;= {tiers[k]['amber']:g}%</font>" for k in order]
    return "Gold GP % colour (green / amber, red below amber): " + " · ".join(parts)


def _gold_gp_pct(v: dict, purity: str = None, size: int = 8):
    """pt.296/297 — Gold GP % = (Making GP + Stone GP) / Net Sales, coloured
    green / amber / red per karat (Settings → GP Thresholds → Gold GP % tiers)."""
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import ParagraphStyle
    from helpers.gold_gp_tiers import tier_for, tier_colors
    p = _gold_gp_pct_value(v)
    if p is None:
        return "—"
    tier = (v.get("gp_tier") if isinstance(v, dict) else None) or tier_for(purity, p)
    tc = tier_colors(tier)
    style = ParagraphStyle(
        f"GoldGp{size}{tier or 'n'}", fontSize=size, leading=size + 2, alignment=2,
        fontName="Helvetica-Bold" if tc else "Helvetica",
        textColor=colors.HexColor("#" + tc["hex"]) if tc else colors.HexColor("#111827"),
        backColor=colors.HexColor("#" + tc["fill"]) if tc else None,
    )
    return Paragraph(f"{p:.1f}%", style)


def _karat_trend_section(kt: dict, section_style, styles) -> list:
    """pt.304 — 'Gold GP % Trend by Karat' table: per karat a tiered GP % row and a
    Net-sales row across the last N months, plus the change vs the previous month."""
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, TableStyle  # Table = the auto-fitting subclass at module level (pt.429)
    from reportlab.lib.styles import ParagraphStyle
    from helpers.gold_gp_tiers import tier_colors
    months = kt.get("months") or []
    karats = kt.get("karats") or []
    n = len(months)
    hdr = ParagraphStyle("KtHdr", parent=styles["Normal"], fontSize=7.5, leading=9, fontName="Helvetica-Bold", textColor=colors.white, alignment=1)
    lbl = ParagraphStyle("KtLbl", parent=styles["Normal"], fontSize=8, leading=10, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"))
    sub = ParagraphStyle("KtSub", parent=styles["Normal"], fontSize=6.5, leading=8, textColor=colors.HexColor("#6B7280"))
    num = ParagraphStyle("KtNum", parent=styles["Normal"], fontSize=7, leading=9, alignment=2, textColor=colors.HexColor("#374151"))
    dash = ParagraphStyle("KtDash", parent=styles["Normal"], fontSize=7.5, leading=9, alignment=2, textColor=colors.HexColor("#9CA3AF"))

    def _pct_cell(p):
        if p.get("gp_pct") is None:
            return Paragraph("—", dash)
        tc = tier_colors(p.get("tier"))
        st = ParagraphStyle(f"KtPct{p.get('tier') or 'n'}", parent=styles["Normal"], fontSize=7.5, leading=9, alignment=2,
                            fontName="Helvetica-Bold" if tc else "Helvetica",
                            textColor=colors.HexColor("#" + tc["hex"]) if tc else colors.HexColor("#111827"),
                            backColor=colors.HexColor("#" + tc["fill"]) if tc else None)
        return Paragraph(f"{p['gp_pct']:.1f}%", st)

    def _delta_cell(k):
        d = k.get("delta_pct")
        if d is None:
            return Paragraph("—", dash)
        glyph, col = ("&#9650;", "#15803D") if d > 0.005 else ("&#9660;", "#B91C1C") if d < -0.005 else ("&#9644;", "#6B7280")
        return Paragraph(f"<font color='{col}'><b>{glyph} {abs(d):.1f} pt</b></font>", ParagraphStyle("KtDelta", parent=styles["Normal"], fontSize=7.5, leading=9, alignment=2))

    data = [[Paragraph("Karat", hdr)] + [Paragraph(m["label"] + ("<br/>(MTD)" if m.get("partial") else ""), hdr) for m in months] + [Paragraph("vs prev<br/>month", hdr)]]
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#B7791F")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for i, k in enumerate(karats):
        r = len(data)
        data.append([Paragraph(f"{k['purity']}<br/><font size=6 color='#6B7280'>Gold GP %</font>", lbl)]
                    + [_pct_cell(p) for p in k["points"]] + [_delta_cell(k)])
        data.append([Paragraph("Net sales (AED)", sub)]
                    + [Paragraph(_fmt_pdf(p["net"]) if p["net"] > 0 else "—", num if p["net"] > 0 else dash) for p in k["points"]] + [""])
        bg = colors.white if i % 2 == 0 else colors.HexColor("#FFFBEB")
        style_cmds += [("BACKGROUND", (0, r), (-1, r + 1), bg),
                       ("LINEBELOW", (0, r), (-1, r), 0.25, colors.HexColor("#F3F4F6")),
                       ("LINEBELOW", (0, r + 1), (-1, r + 1), 0.75, colors.HexColor("#CBD5E1"))]
    avail = 180 * 2.83  # ≈ A4 text width (mm → pt)
    month_w = (avail - 62 - 52) / max(n, 1)
    t = Table(data, colWidths=[62] + [month_w] * n + [52], repeatRows=1)
    t.setStyle(TableStyle(style_cmds))
    scope = kt.get("branches")
    scope_txt = f" · {', '.join(sorted({b.split(' ')[-1] if b.startswith('AL ') else b for b in scope}))}" if scope else " · all stores"
    cap = Paragraph(
        f"Gold GP % = (Making GP + Stone GP) ÷ Net sales, per calendar month{scope_txt}. "
        f"Colours follow the per-karat tiers above; &#9650;/&#9660; = change in percentage points vs the previous month.",
        ParagraphStyle("KtCap", parent=styles["Normal"], fontSize=6.5, leading=8, textColor=colors.HexColor("#6B7280")))
    from reportlab.platypus import KeepTogether
    return [KeepTogether([Paragraph(f"Gold GP % Trend by Karat — last {n} months", section_style), t, cap])]


def _generate_pdf(kpi: dict, period_info: dict, branches: list = None, salespeople: list = None, branch_gold_purity: dict = None, branch_studded_articles: dict = None, name_to_code: dict = None, monthly_trend: list = None, targets_data: dict = None, target_history: list = None, lite: bool = False, monthly_trend_group: list = None, salesperson_periodicity: list = None, category_periodicity: list = None, slow_pace_bottom5: list = None, promo_expense: dict = None, walkin_summary: dict = None, karat_trend: dict = None, staff_targets: dict = None):
    # v213.76 — Smart Variance Spotlight helper. Surfaces 1–3 short
    # sentences highlighting the most interesting movers across the
    # already-aggregated DTD/MTD/YTD data so leadership doesn't have to
    # hunt for the story inside the dense tables. Each sentence is
    # scored by significance + magnitude; only the top 3 ship.
    def _spotlight_lines(_period_info: dict, _branches: list, _cats: list, _sps: list) -> list:
        try:
            from datetime import datetime as _dt
            _df = (_period_info or {}).get("date_from") or ""
            _dt_ = (_period_info or {}).get("date_to") or ""
            _today = _dt.utcnow().date()

            def _days(a: str, b: str) -> int:
                try:
                    da = _dt.strptime(a[:10], "%Y-%m-%d").date()
                    db = _dt.strptime(b[:10], "%Y-%m-%d").date()
                    return max(1, (db - da).days + 1)
                except Exception:
                    return 1

            dtd_days = _days(_df, _dt_) if (_df and _dt_) else 1
            # MTD: from 1st of selected month to date_to (or today if missing)
            _yy = int((_period_info or {}).get("year") or _today.year)
            _mm = int((_period_info or {}).get("month") or _today.month)
            mtd_days = _days(f"{_yy:04d}-{_mm:02d}-01", _dt_ or _today.isoformat())
            ytd_days = _days(f"{_yy:04d}-01-01", _dt_ or _today.isoformat())

            lines: list = []  # (score, sentence)

            # --- (1) Category over-performance: which category's DTD GP-rate
            # most exceeds its YTD-normalised pace?
            for c in (_cats or []):
                ytd_gp = (c.get("ytd") or {}).get("gp", 0) or 0
                dtd_gp = (c.get("dtd") or {}).get("gp", 0) or 0
                if ytd_gp <= 0 or dtd_gp <= 0:
                    continue
                ytd_daily_pace = ytd_gp / ytd_days
                dtd_daily_pace = dtd_gp / dtd_days
                if ytd_daily_pace <= 0:
                    continue
                ratio = dtd_daily_pace / ytd_daily_pace
                if ratio < 1.20:
                    continue
                lines.append((
                    ratio,
                    f"<b>{c.get('label') or c.get('category')}</b> is running at "
                    f"<b>{ratio:.1f}\u00D7</b> its YTD-normalised daily GP pace this range "
                    f"(DTD AED {dtd_gp:,.0f} vs YTD daily AED {ytd_daily_pace:,.0f})."
                ))

            # --- (2) Branch outperformance: which branch's DTD sales beat
            # the same-period peer by the largest margin?
            br_dtd_sales = []
            for br in (_branches or []):
                bd = br.get("dtd") or {}
                bds = bd.get("sales") or {}
                actual = (bds.get("actual") or 0)
                if actual > 0:
                    br_dtd_sales.append((br.get("branch") or "—", actual))
            if len(br_dtd_sales) >= 2:
                br_dtd_sales.sort(key=lambda x: -x[1])
                top_b, top_v = br_dtd_sales[0]
                second_b, second_v = br_dtd_sales[1]
                if second_v > 0:
                    edge = top_v / second_v
                    if edge >= 1.20:
                        lines.append((
                            edge,
                            f"<b>{(top_b or '').title()}</b> outperformed <b>{(second_b or '').title()}</b> "
                            f"by <b>{(edge - 1) * 100:.0f}%</b> on DTD sales "
                            f"(AED {top_v:,.0f} vs AED {second_v:,.0f})."
                        ))

            # --- (3) Salesperson star: highest DTD GP per day in the range.
            best_sp = None
            best_rate = 0.0
            for sp in (_sps or [])[:15]:  # top-25 input → only inspect top-15
                dtd_gp = (sp.get("dtd") or {}).get("gp", 0) or 0
                if dtd_gp <= 0:
                    continue
                rate = dtd_gp / dtd_days
                if rate > best_rate:
                    best_rate = rate
                    best_sp = sp
            if best_sp and best_rate > 0:
                name = (best_sp.get("sales_person") or "").title()
                branch = (best_sp.get("branch") or "").title()
                lines.append((
                    best_rate / 1000.0,  # use the absolute rate for ranking magnitude
                    f"Top single-seller this range: <b>{name}</b> ({branch}) — "
                    f"AED {(best_sp.get('dtd') or {}).get('gp', 0):,.0f} GP across "
                    f"{dtd_days} day{'s' if dtd_days != 1 else ''}."
                ))

            # Rank by score (desc) and return top 3 sentences.
            lines.sort(key=lambda t: -t[0])
            return [s for _, s in lines[:3]]
        except Exception:
            return []
    # v213.34 refactor: ARTICLE_LABELS lives in routes.sales_dashboard alongside
    # the rest of the article-type domain logic. A deferred (function-local)
    # import keeps `reports.pdf_generator` free of any top-level dependency on
    # `routes.sales_dashboard`, breaking what would otherwise be a circular
    # import (`sales_dashboard` imports `_generate_pdf` from this module).
    from routes.sales_dashboard import ARTICLE_LABELS
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, TableStyle, Paragraph, Spacer, KeepTogether, PageBreak  # Table = auto-fitting subclass (pt.429)
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    import os as _os

    # Path to the official Dirham symbol (extracted from CBUAE guideline).
    # v211.1 (16/05/2026): Switched from `dirham.png` (1497x1310 RGBA — ~7.8MB
    # uncompressed per `<img>` parse in a Paragraph) to a 64x56 downscaled
    # `dirham_inline.png` (~14KB uncompressed). With ~200+ monetary cells per
    # all-branches PDF, the original size was OOM'ing the Render free tier
    # (502 Bad Gateway after v211 added inline glyphs to every cell). The
    # tiny inline version renders identically at fontSize 8-13 but uses
    # ~500x less RAM per parse.
    _DIRHAM_PATH = _os.path.join(_os.path.dirname(__file__), "..", "static", "img", "dirham_inline.png")
    _DIRHAM_PATH = _os.path.abspath(_DIRHAM_PATH)
    if not _os.path.exists(_DIRHAM_PATH):
        # Fallback to the high-res asset if the inline copy is missing
        _DIRHAM_PATH = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "static", "img", "dirham.png"))
    _HAS_DIRHAM = _os.path.exists(_DIRHAM_PATH)

    def _dh(amount_str: str, size: int = 10) -> str:
        """Inline-image the dirham glyph before an amount for use inside Paragraph flowables.
        pt.351: glyph height == digit height (0.70 × font size), bottom on the baseline — same rule as the PO PDF."""
        if _HAS_DIRHAM:
            h = round(size * 0.70, 2)
            return f'<img src="{_DIRHAM_PATH}" width="{round(h * 1.153, 2)}" height="{h}" valign="baseline"/>&nbsp;{amount_str}'
        return f"AED {amount_str}"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    elements = []

    # v211 (15/05/2026): Helpers for using the Dirham glyph inside Table cells.
    # ReportLab Tables accept Paragraph objects as cells — by wrapping the
    # `_dh(...)` markup in a Paragraph we can render the official Dirham
    # symbol (instead of plain "AED" text) consistently across every table:
    # KPI Summary, Purity Breakdowns, Branch-wise Performance, Employee
    # Rankings, etc. The narrower glyph also frees ~14pt per cell, fixing
    # the cramped Staff/Avg-Day overlap reported on the Branch-wise table.
    _dh_cell_style_7 = ParagraphStyle("DhCell7", parent=styles["Normal"], fontSize=7, alignment=2, leading=9, textColor=colors.HexColor("#111827"))
    _dh_cell_style_8 = ParagraphStyle("DhCell8", parent=styles["Normal"], fontSize=8, alignment=2, leading=10, textColor=colors.HexColor("#111827"))
    _dh_cell_style_9 = ParagraphStyle("DhCell9", parent=styles["Normal"], fontSize=9, alignment=2, leading=11, textColor=colors.HexColor("#111827"))
    _dh_cell_style_9b = ParagraphStyle("DhCell9b", parent=styles["Normal"], fontSize=9, alignment=2, leading=11, textColor=colors.HexColor("#111827"), fontName="Helvetica-Bold")

    def _dh_cell(amount_val, size: int = 9, bold: bool = False):
        """Return a Paragraph with a PLAIN formatted amount (no currency glyph).
        v239 (06/2026): per user request the repeated Dirham glyph was removed
        from every table cell — the currency is now shown ONCE in each money
        column header as "(AED)". The glyph is kept only on the headline KPI
        tiles + AVG TICKET chip on the cover page."""
        amt = _fmt_pdf(amount_val) if not isinstance(amount_val, str) else amount_val
        if size == 7:
            style = _dh_cell_style_7
        elif size == 8:
            style = _dh_cell_style_8
        else:
            style = _dh_cell_style_9b if bold else _dh_cell_style_9
        return Paragraph(amt, style)

    # v239 (06/2026): white/bold header-cell Paragraphs so a money-column header
    # can carry a "(AED)" tag and WRAP inside a tight column instead of
    # overflowing (plain string cells do NOT wrap in ReportLab). `align`:
    # 1=centre (default), 2=right (to match right-aligned numeric columns).
    _hdr_style_9 = ParagraphStyle("HdrCell9", parent=styles["Normal"], fontSize=9, leading=10, fontName="Helvetica-Bold", textColor=colors.white, alignment=1)
    _hdr_style_8 = ParagraphStyle("HdrCell8", parent=styles["Normal"], fontSize=8, leading=9, fontName="Helvetica-Bold", textColor=colors.white, alignment=1)
    def _hdr(text, size: int = 9, align: int = 1):
        base = _hdr_style_8 if size == 8 else _hdr_style_9
        if align == 1:
            return Paragraph(text, base)
        return Paragraph(text, ParagraphStyle(f"HdrCell{size}a{align}", parent=base, alignment=align))
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    elements = []

    # Title
    title_style = ParagraphStyle("ReportTitle", parent=styles["Heading1"], fontSize=16, spaceAfter=4, textColor=colors.HexColor("#8B1A3A"))
    sub_style = ParagraphStyle("ReportSub", parent=styles["Normal"], fontSize=10, textColor=colors.HexColor("#64748B"), spaceAfter=2)
    branch_style = ParagraphStyle("BranchInfo", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#8B1A3A"), spaceAfter=10)
    section_style = ParagraphStyle("SectionTitle", parent=styles["Heading2"], fontSize=12, spaceBefore=14, spaceAfter=6, textColor=colors.HexColor("#1A1A2E"), keepWithNext=True)

    # v213.1 (18/05/2026): embed a "Scan to view live" QR on the cover.
    # User-approved enhancement — lets recipients of an emailed/printed
    # PDF jump straight to the live mobile dashboard for the latest
    # numbers, instead of being stuck with the stale snapshot they were
    # sent. Falls back to plain title-only if qrcode is missing or fails.
    qr_flowable = None
    try:
        import qrcode as _qrlib
        import os as _os
        from reportlab.platypus import Image as _RLImage
        _mobile_url = _os.environ.get("NISHKA_MOBILE_URL", "https://nishka-frontend.onrender.com")
        _qr = _qrlib.QRCode(
            version=1, error_correction=_qrlib.constants.ERROR_CORRECT_L,
            box_size=4, border=1,
        )
        _qr.add_data(_mobile_url)
        _qr.make(fit=True)
        _qr_img = _qr.make_image(fill_color="#1A1A2E", back_color="white")
        _qr_buf = io.BytesIO()
        _qr_img.save(_qr_buf, format="PNG")
        _qr_buf.seek(0)
        qr_flowable = _RLImage(_qr_buf, width=58, height=58)
    except Exception as _qe:
        logger.warning(f"QR generation skipped: {_qe!r}")

    if qr_flowable is not None:
        # Render the title on the left, QR + caption on the right. Table
        # column widths must sum to A4 usable width (180 mm @ 15 mm side
        # margins → ~510 pt).
        qr_caption_style = ParagraphStyle(
            "QrCaption", parent=styles["Normal"], fontSize=7,
            textColor=colors.HexColor("#64748B"), alignment=1, leading=8,
        )
        qr_stack = [
            qr_flowable,
            Paragraph("Scan to view live", qr_caption_style),
        ]
        header_tbl = Table(
            [[Paragraph("Nishka Jewellery - Sales Report", title_style), qr_stack]],
            colWidths=[440, 70],
        )
        header_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (0, 0), "MIDDLE"),
            ("VALIGN", (1, 0), (1, 0), "TOP"),
            ("LEFTPADDING",   (0, 0), (-1, -1), 0),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
            ("TOPPADDING",    (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ]))
        elements.append(header_tbl)
    else:
        elements.append(Paragraph("Nishka Jewellery - Sales Report", title_style))
    period_text = period_info.get("label", "")
    if period_info.get("date_from") and period_info.get("date_to"):
        def _to_ddmmyyyy(d):
            try:
                parts = d.split("-")
                return f"{parts[2]}/{parts[1]}/{parts[0]}"
            except Exception:
                return d
        # v213.40.1 (20/05/2026): the previous version appended a "(from
        # to)" parenthetical to the period label which, for custom-range
        # exports, duplicated dates already in the label
        # ("19/05/2026 → 19/05/2026 (19/05/2026 to 19/05/2026)"). The
        # label itself is now the canonical render; we only add the
        # parenthetical for Month / Year labels where the user benefits
        # from seeing the explicit date range. We detect that by checking
        # for digit chars in the label — if it already carries date
        # strings, skip the redundant suffix.
        date_from_d = _to_ddmmyyyy(period_info["date_from"])
        date_to_d = _to_ddmmyyyy(period_info["date_to"])
        # Single-day shortcut: collapse "19/05/2026 → 19/05/2026" → "19/05/2026"
        if period_info["date_from"] == period_info["date_to"]:
            period_text = date_from_d
        else:
            # If label already contains digit-formatted dates, trust it.
            # Otherwise (e.g. "May 2026", "2026") append the explicit range.
            has_explicit_dates = any(c.isdigit() and "/" in period_text for c in period_text) or "/" in period_text
            if not has_explicit_dates:
                period_text += f" ({date_from_d} to {date_to_d})"
    elements.append(Paragraph(period_text, sub_style))

    # Branch info line
    branches_selected = period_info.get("branches_selected", [])
    if not branches_selected and branches:
        branches_selected = [b.get("branch", "") for b in branches]
    if branches_selected:
        if len(branches_selected) <= 3:
            branch_text = "Branches: " + ", ".join(branches_selected)
        else:
            branch_text = f"Branches: All ({len(branches_selected)} branches)"
    else:
        branch_text = "Branches: All"
    elements.append(Paragraph(branch_text, branch_style))

    # v211.6 (16/05/2026): show selected article-type filter right under the
    # Branches line so directors can confirm at-a-glance that the PDF
    # respects the same filter they applied on the dashboard. Without this
    # the user had no way to tell from the PDF itself whether the article
    # picker on mobile had taken effect — the numbers just changed and they
    # had to compare against the screen.
    articles_selected = period_info.get("articles_selected", []) if isinstance(period_info, dict) else []
    if articles_selected:
        _labels = [ARTICLE_LABELS.get(a, a) for a in articles_selected]
        if len(_labels) <= 3:
            articles_text = "Articles: " + ", ".join(_labels)
        else:
            articles_text = f"Articles: {len(_labels)} types selected"
        elements.append(Paragraph(articles_text, branch_style))
    elements.append(Spacer(1, 4))

    # ============ QUICK INSIGHTS CHIPS ============
    # v211.1 (16/05/2026): A row of "at-a-glance" chips just under the period
    # header so directors can scan the headline narrative in one second
    # without reading any tables. Each chip has a soft tinted background
    # and a short icon-less label (we deliberately avoid emoji per the
    # design guidelines — colour + bold label do the visual lifting).
    try:
        _qi_total_sales = kpi.get('turnover_net', 0) or kpi.get('total_sales', 0)
        _qi_total_gp = kpi.get('gross_profit', 0)
        _qi_total_bills = kpi.get('total_bills', 0)
        _qi_studded = kpi.get('diamond_silver_value', 0)
        _qi_margin = (_qi_total_gp / _qi_total_sales * 100) if _qi_total_sales else 0
        _qi_avg_ticket = (_qi_total_sales / _qi_total_bills) if _qi_total_bills else 0
        _qi_studded_mix = (_qi_studded / _qi_total_sales * 100) if _qi_total_sales else 0

        # v213.51 — Sales aggregations exclude HO branch (head-office is
        # not a retail store and has no sales). Keep HO available for
        # incentive calculations elsewhere (HO staff still earn incentives
        # based on company-wide performance) — only the cover-page chips
        # and per-branch comparison ignore it.
        _sales_branches = [
            b for b in (branches or [])
            if str(b.get('branch') or '').upper().strip() not in ("HO", "HEAD OFFICE", "HEADOFFICE")
        ]

        # v213.51 — Top branch by GROSS PROFIT (was net sales). The user
        # explicitly wants TOP BRANCH to reward profitability, not raw
        # turnover. A branch that turns over AED 2M at 4% margin is NOT
        # the "top" branch — a branch doing AED 1.5M at 11% margin is.
        _qi_top_branch = None
        _qi_top_branch_share = 0
        if _sales_branches and len(_sales_branches) > 1:
            _by_gp = sorted(
                _sales_branches,
                key=lambda x: -(x.get('profit', x.get('total_profit', x.get('gross_profit', 0))) or 0),
            )
            if _by_gp:
                top = _by_gp[0]
                top_gp = top.get('profit', top.get('total_profit', top.get('gross_profit', 0))) or 0
                _qi_top_branch_share = (top_gp / _qi_total_gp * 100) if _qi_total_gp else 0
                _qi_top_branch = top.get('branch', '')

        # Top employee by profit (only when we have salespeople data)
        _qi_top_emp = None
        if salespeople:
            _emp_sorted = sorted(salespeople, key=lambda x: -(x.get('total_profit', 0) or 0))
            if _emp_sorted and (_emp_sorted[0].get('total_profit') or 0) > 0:
                _qi_top_emp = _emp_sorted[0].get('sales_person', '')

        chip_label_style = ParagraphStyle("ChipLabel", parent=styles["Normal"], fontSize=7, textColor=colors.HexColor("#6B7280"), alignment=1, leading=8)
        chip_value_style_purple = ParagraphStyle("ChipValueP", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#7C3AED"), alignment=1, leading=11)
        chip_value_style_green = ParagraphStyle("ChipValueG", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#15803D"), alignment=1, leading=11)
        chip_value_style_blue = ParagraphStyle("ChipValueB", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#1565C0"), alignment=1, leading=11)
        chip_value_style_amber = ParagraphStyle("ChipValueA", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#B45309"), alignment=1, leading=11)

        def _chip(label, value_text, value_style):
            return [Paragraph(label, chip_label_style), Spacer(1, 1), Paragraph(value_text, value_style)]

        # Margin chip — colour by health (red <5%, amber 5-8%, green ≥8%)
        if _qi_margin >= 8:
            margin_style = chip_value_style_green
        elif _qi_margin >= 5:
            margin_style = chip_value_style_amber
        else:
            margin_style = ParagraphStyle("ChipValueR", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#B91C1C"), alignment=1, leading=11)

        chips = []
        # Always-present chips
        chips.append(_chip("MARGIN", f"{_qi_margin:.1f}%", margin_style))
        chips.append(_chip("AVG TICKET", _dh(f"{_fmt_pdf(_qi_avg_ticket)}", 9), chip_value_style_blue))
        chips.append(_chip("STUDDED MIX", f"{_qi_studded_mix:.1f}%", chip_value_style_purple))
        # Conditional chips (only when meaningful)
        if _qi_top_branch:
            chips.append(_chip("TOP BRANCH", f"{_qi_top_branch} · {_qi_top_branch_share:.0f}%", chip_value_style_green))
        if _qi_top_emp:
            # v213.51 — User wants employee names trimmed to first 2 words
            # everywhere ("name for only 2 words"). "SAYYED BINIYAMIN KEEKOTTE
            # MADATHINGAL" → "SAYYED BINIYAMIN".
            _emp_parts = (_qi_top_emp or "").split()
            _emp_short = " ".join(_emp_parts[:2]) if _emp_parts else _qi_top_emp
            chips.append(_chip("TOP EARNER", _emp_short, chip_value_style_amber))

        # v212.0 (16/05/2026): Gold Making Discount chip — only when the
        # metric is computable for this period. Tier-coloured (green/amber/red)
        # so the cover page tells directors at-a-glance whether discounting
        # is healthy, watch, or in alert territory. User explicitly asked
        # for an alert when the figure crosses 50% so the chip turns red.
        gmd = (kpi.get("gold_making_discount") or {}) if isinstance(kpi, dict) else {}
        if gmd.get("available"):
            combined = gmd.get("combined") or {}
            pct = combined.get("discount_pct")
            tier = combined.get("tier", "amber")
            if tier == "green":
                gmd_style = chip_value_style_green
            elif tier == "amber":
                gmd_style = chip_value_style_amber
            else:  # red — alert
                gmd_style = ParagraphStyle(
                    "ChipValueGmdR", parent=styles["Normal"], fontSize=9,
                    fontName="Helvetica-Bold", textColor=colors.HexColor("#B91C1C"),
                    alignment=1, leading=11,
                )
            if pct is not None:
                chips.append(_chip("GOLD DISC %", f"{pct:.1f}%", gmd_style))

        # Lay out chips on a single row with equal widths
        if chips:
            page_width = 180  # rough mm of usable A4 width
            col_w = int((180 * 2.834) / len(chips))  # mm → points
            chip_table = Table([chips], colWidths=[col_w] * len(chips), rowHeights=[30])
            chip_table.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8F9FB")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                ("LINEAFTER", (0, 0), (-2, -1), 0.5, colors.HexColor("#E5E7EB")),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            elements.append(chip_table)
            elements.append(Spacer(1, 6))
    except Exception as _qi_err:
        logger.warning(f"Quick Insights chips build failed, continuing: {_qi_err}")
    # ============ END QUICK INSIGHTS CHIPS ============

    # ============ HIGHLIGHTS COVER PAGE ============
    # Top KPI tiles + Top-5 Performers across all branches, on page 1 for leadership at-a-glance
    try:
        # BUG FIX (v209 — 15/05/2026): Use `turnover_net` (post-discount Net
        # amount) for the header tile labelled "TURNOVER (NET)" — the previous
        # code preferred `total_sales` (pre-discount Sales) which made the
        # header tile show AED 1,575,229.06 while the KPI Summary table
        # (which already used turnover_net) showed AED 1,509,470.63 for the
        # SAME period. The label says "TURNOVER (NET)" so the NET value wins.
        # Profit margin and the Branch-wise Performance "Sales" column are
        # also recomputed against the same net figure for consistency.
        total_sales_val = kpi.get('turnover_net', 0) or kpi.get('total_sales', 0)
        gross_profit_val = kpi.get('gross_profit', 0)
        margin_val = ((gross_profit_val / total_sales_val) * 100) if total_sales_val else 0
        gold_wt_val = kpi.get('total_gold_weight', 0)
        studded_val = kpi.get('diamond_silver_value', 0)
        total_bills_val = kpi.get('total_bills', 0)

        tile_label_style = ParagraphStyle("TileLabel", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#6B7280"), alignment=1)
        tile_value_style = ParagraphStyle("TileValue", parent=styles["Normal"], fontSize=13, fontName="Helvetica-Bold", textColor=colors.HexColor("#8B1A3A"), alignment=1, leading=16)

        def _tile(label, value):
            return [Paragraph(label.upper(), tile_label_style), Spacer(1, 4), Paragraph(value, tile_value_style)]

        tile_row1 = [
            _tile("Turnover (Net)", _dh(f"{_fmt_pdf(total_sales_val)}", 13)),
            _tile("Gross Profit", _dh(f"{_fmt_pdf(gross_profit_val)}", 13)),
            _tile("GP", f"{margin_val:.1f}%"),
        ]
        tile_row2 = [
            _tile("Gold Weight", f"{gold_wt_val:,.1f} gm"),
            _tile("Studded Value", _dh(f"{_fmt_pdf(studded_val)}", 13)),
            _tile("Total Bills", f"{total_bills_val:,}"),
        ]
        tiles_table = Table([tile_row1, tile_row2], colWidths=[180, 180, 180], rowHeights=[55, 55])
        tiles_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#8B1A3A")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5D4DA")),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFBFC")),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        elements.append(Spacer(1, 6))
        elements.append(tiles_table)
        # pt.43 — Confidence line right under the KPI headline so a
        # branch-scoped recipient instantly trusts the numbers are their
        # store(s) only (user-approved improvement).
        if branches_selected:
            _covers = (", ".join(branches_selected) if len(branches_selected) <= 3
                       else f"All {len(branches_selected)} branches")
        else:
            _covers = "All branches"
        _covers_style = ParagraphStyle(
            "KpiCovers", parent=styles["Normal"], fontSize=8.5,
            textColor=colors.HexColor("#6B7280"), alignment=1, spaceBefore=5)
        elements.append(Paragraph(f"This report covers: <b>{_covers}</b>", _covers_style))
        elements.append(Spacer(1, 14))

        # ============ TARGETS — MTD & YTD ============
        # User explicitly asked for the target/achievement section to be
        # included in PDF/Excel. Pulled from /branch-targets/comprehensive
        # via the export endpoint. Coloured tier (red/amber/green) so
        # leadership can scan in one glance.
        try:
            t_totals = (targets_data or {}).get("totals") or {}
            # v213.40 (20/05/2026): when the user picked a partial-month
            # range (single day / sub-month custom), the backend now
            # provides a `dtd` block holding the range total. The "MTD"
            # row continues to reflect 1st-of-month → date_to (true
            # month-to-date). `dtd_label` carries the human-readable
            # range string ("19/05/2026" or "15/05/2026 → 19/05/2026")
            # so the table doesn't show a bare "DTD" code that needs
            # decoding.
            t_dtd = t_totals.get("dtd") or {}
            t_dtd_label = t_totals.get("dtd_label") or ""
            t_mtd = t_totals.get("mtd") or {}
            t_ytd = t_totals.get("ytd") or {}
            if t_dtd or t_mtd or t_ytd:
                _tier_bg = {
                    "green": colors.HexColor("#D1FAE5"),
                    "amber": colors.HexColor("#FEF3C7"),
                    "red": colors.HexColor("#FEE2E2"),
                }
                _tier_fg = {
                    "green": colors.HexColor("#065F46"),
                    "amber": colors.HexColor("#92400E"),
                    "red": colors.HexColor("#991B1B"),
                }
                tgt_head_style = ParagraphStyle("TgtHead", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#FFFFFF"), alignment=1)
                tgt_label_style = ParagraphStyle("TgtLabel", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#6B7280"), alignment=0)
                tgt_value_style = ParagraphStyle("TgtVal", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=2)
                # v211.8 (16/05/2026): smaller variant for the 4 money cells in the
                # Targets table. 8-digit values like "Đ 43,578,431.35" wouldn't fit
                # at fontSize 9 in the available column width without wrapping the
                # `.35` decimal onto a 2nd line — user reported the misalignment.
                tgt_value_style_sm = ParagraphStyle("TgtValSm", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=2, leading=10)
                tgt_delta_style = ParagraphStyle("TgtDelta", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=1, leading=10)

                def _tgt_pct_cell(metric: dict) -> str:
                    # pt.428 — the column header already says "Sales %" / "GP %": no "%" on the value, so 3-digit
                    # achievements like 119.9 stay on one line in the 42–46pt column instead of wrapping the sign.
                    pct = metric.get("achievement_pct") or 0
                    return f"{pct:.1f}"

                # v211.3 (16/05/2026): "vs Pace" delta — answers the user
                # question "who is furthest behind right now?". For MTD we
                # compute the elapsed-days pace inside the report month
                # (e.g. day 13 of May → pace = 13/31 ≈ 41.9%). YTD pace =
                # day-of-year / total days in year. Delta = achievement_pct
                # - pace_pct: positive = ahead of schedule (green), 0..-5 =
                # on track (amber), <-5 = behind (red). Worst of Sales/GP
                # used so the laggard column dominates — exactly what the
                # daily 5-min leadership review wants to see.
                import datetime as _dt
                _pi_from = (period_info or {}).get("date_from") or ""
                _pi_to = (period_info or {}).get("date_to") or ""
                _pi_lastdd = (period_info or {}).get("last_data_date") or ""

                def _parse_ymd(s: str):
                    try:
                        parts = s.split("-")
                        if len(parts) < 3:
                            return None
                        return _dt.date(int(parts[0]), int(parts[1]), int(parts[2]))
                    except Exception:
                        return None
                # Fall back to last_data_date if explicit date_to wasn't
                # provided (e.g. /v2/export-report-direct?year=&month= passes
                # an empty date_to but populates last_data_date from the
                # dashboard payload).
                _date_to = _parse_ymd(_pi_to) or _parse_ymd(_pi_lastdd)
                _date_from = _parse_ymd(_pi_from)
                # If only num_data_days is available (no usable date_to),
                # infer date_to as today and date_from as today - num_days.
                if _date_to is None:
                    _nd = int(kpi.get("num_data_days") or 0)
                    if _nd > 0:
                        _date_to = _dt.date.today()
                        _date_from = _date_to - _dt.timedelta(days=_nd - 1)

                def _days_in_month(y: int, m: int) -> int:
                    if m == 12:
                        return 31
                    return (_dt.date(y, m + 1, 1) - _dt.date(y, m, 1)).days

                def _pace_pct(period_key: str) -> float:
                    """Return the expected pace (0..100) based on elapsed
                    days inside the reporting period. Falls back to 100 if
                    we cannot infer dates (which makes the delta = achievement
                    - 100, i.e. "gap to target")."""
                    if not _date_to:
                        return 100.0
                    if period_key == "mtd":
                        y, m = _date_to.year, _date_to.month
                        month_total = _days_in_month(y, m)
                        # If date_from is in the same month use that, else
                        # assume MTD starts at day 1 of date_to's month.
                        if _date_from and _date_from.year == y and _date_from.month == m:
                            start = _date_from
                        else:
                            start = _dt.date(y, m, 1)
                        elapsed = (_date_to - start).days + 1
                        return min(100.0, max(0.0, (elapsed / month_total) * 100))
                    # ytd
                    y = _date_to.year
                    year_start = _dt.date(y, 1, 1)
                    year_total = (_dt.date(y, 12, 31) - year_start).days + 1
                    elapsed = (_date_to - year_start).days + 1
                    return min(100.0, max(0.0, (elapsed / year_total) * 100))

                def _delta_paragraph(sales: dict, gp: dict, period_key: str):
                    """Build the 'vs Pace' cell: take the worse of (sales
                    delta, gp delta) so underperformers visually pop, with
                    a tier-tinted background. A DTD row has no pace — the user picked the range (pt.453: also in
                    the branch tables; before, DTD rows were judged against the YTD pace)."""
                    if period_key == "dtd":
                        return Paragraph("—", tgt_delta_style), "amber"
                    pace = _pace_pct(period_key)
                    s_pct = float(sales.get("achievement_pct") or 0)
                    g_pct = float(gp.get("achievement_pct") or 0)
                    s_delta = s_pct - pace
                    g_delta = g_pct - pace
                    worst_delta = s_delta if s_delta <= g_delta else g_delta
                    arrow = "▲" if worst_delta >= 0 else "▼"
                    sign = "+" if worst_delta >= 0 else ""
                    if worst_delta >= 0:
                        tier = "green"
                    elif worst_delta >= -5:
                        tier = "amber"
                    else:
                        tier = "red"
                    txt = f"<b>{arrow} {sign}{worst_delta:.1f}%</b>"
                    return Paragraph(txt, tgt_delta_style), tier

                rows_data = [
                    [
                        Paragraph("Period", tgt_head_style),
                        Paragraph("Sales Actual (AED)", tgt_head_style),
                        Paragraph("Sales Target (AED)", tgt_head_style),
                        Paragraph("Sales %", tgt_head_style),
                        Paragraph("GP Actual (AED)", tgt_head_style),
                        Paragraph("GP Target (AED)", tgt_head_style),
                        Paragraph("GP %", tgt_head_style),
                        Paragraph("vs Pace", tgt_head_style),
                    ],
                ]
                tier_meta: list = []  # (row_idx, sales_tier, gp_tier, delta_tier)
                # v213.40: DTD row only renders when the user picked a
                # partial-month range (single day or sub-month custom).
                # Otherwise it's omitted entirely so legacy month/year
                # exports keep the familiar MTD + YTD shape.
                rows_to_render: list = []
                if t_dtd:
                    rows_to_render.append(("DTD", t_dtd))
                rows_to_render.append(("MTD", t_mtd))
                rows_to_render.append(("YTD", t_ytd))
                for label, m in rows_to_render:
                    if not m:
                        continue
                    s = m.get("sales") or {}
                    g = m.get("gp") or {}
                    # DTD has no meaningful "pace" — the user picked a
                    # specific range so by definition they're at 100% of
                    # elapsed time. Show a neutral "—" instead of a
                    # red/green badge that would imply judgement.
                    if label == "DTD":
                        _delta_para = Paragraph("—", tgt_delta_style)
                        _delta_tier = "amber"
                    else:
                        _delta_para, _delta_tier = _delta_paragraph(
                            s, g, "mtd" if label == "MTD" else "ytd"
                        )
                    # v213.40.1 (20/05/2026): the DTD row no longer carries
                    # an inline date sub-label. The date is already in the
                    # report header (e.g. "19/05/2026" or "15/05/2026 →
                    # 19/05/2026") so duplicating it here was visual noise.
                    # `dtd_label` is still kept on the backend payload in
                    # case a future Excel export wants it.
                    period_cell = f"<b>{label}</b>"
                    rows_data.append([
                        Paragraph(period_cell, tgt_label_style),
                        # v211.8 (16/05/2026): money cells dropped from fontSize=9 → 8 so
                        # 8-digit values like "Đ 43,578,431.35" fit on ONE line at the
                        # wider 80pt column. Pre-fix the .35/.44/.51 decimals were
                        # wrapping to a second line which broke vertical alignment with
                        # the % and Period cells.
                        Paragraph(_fmt_pdf(s.get('actual') or 0), tgt_value_style_sm),
                        Paragraph(_fmt_pdf(s.get('target') or 0), tgt_value_style_sm),
                        Paragraph(_tgt_pct_cell(s), tgt_value_style),
                        Paragraph(_fmt_pdf(g.get('actual') or 0), tgt_value_style_sm),
                        Paragraph(_fmt_pdf(g.get('target') or 0), tgt_value_style_sm),
                        Paragraph(_tgt_pct_cell(g), tgt_value_style),
                        _delta_para,
                    ])
                    tier_meta.append((len(rows_data) - 1, s.get("tier") or "red", g.get("tier") or "red", _delta_tier))

                # v211.8 (16/05/2026): rebalanced column widths to fix the
                # user-reported wrap bug — "Perio/d", "Sales/%", and money
                # decimals (.35/.44) were dropping to a second line.
                # Total = 44+80+80+46+80+80+42+58 = 510pt (A4 usable @ 15mm margins).
                # Period: 38→44 (fits "Period" + side padding on one line)
                # Money cols: 72→80 (fits 8-digit values like 43,578,431.35)
                # Sales %: 45→46 (fits "Sales %" on one line at fontSize 9 bold)
                # GP %: 45→42 ("GP %" is shorter — frees 3pt for money cols)
                tgt_table = Table(rows_data, colWidths=[44, 80, 80, 46, 80, 80, 42, 58])
                tgt_style_cmds = [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")),
                    ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#8B1A3A")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
                # Tint the % cells by tier so the user can scan in one
                # second which line is healthy / borderline / behind.
                for r_idx, s_tier, g_tier, d_tier in tier_meta:
                    tgt_style_cmds.append(("BACKGROUND", (3, r_idx), (3, r_idx), _tier_bg.get(s_tier, colors.white)))
                    tgt_style_cmds.append(("TEXTCOLOR", (3, r_idx), (3, r_idx), _tier_fg.get(s_tier, colors.black)))
                    tgt_style_cmds.append(("BACKGROUND", (6, r_idx), (6, r_idx), _tier_bg.get(g_tier, colors.white)))
                    tgt_style_cmds.append(("TEXTCOLOR", (6, r_idx), (6, r_idx), _tier_fg.get(g_tier, colors.black)))
                    # vs Pace cell — independent tier (computed from elapsed-days delta)
                    tgt_style_cmds.append(("BACKGROUND", (7, r_idx), (7, r_idx), _tier_bg.get(d_tier, colors.white)))
                    tgt_style_cmds.append(("TEXTCOLOR", (7, r_idx), (7, r_idx), _tier_fg.get(d_tier, colors.black)))
                tgt_table.setStyle(TableStyle(tgt_style_cmds))
                elements.append(Paragraph("Targets — Sales & GP Achievement", section_style))

                # v213.76 — Smart Variance Spotlight: 1–3 sentence callout
                # at the very top of the Targets section. Picks the most
                # interesting movers from the DTD/MTD/YTD data we already
                # aggregate. Empty when no partial range (DTD missing) or
                # when nothing stands out — never adds noise.
                _spot_lines = _spotlight_lines(
                    period_info,
                    (targets_data or {}).get("branches") or [],
                    category_periodicity or [],
                    salesperson_periodicity or [],
                )
                if _spot_lines:
                    _spot_para_style = ParagraphStyle(
                        "Spotlight", parent=styles["Normal"], fontSize=9,
                        leading=12, textColor=colors.HexColor("#0F172A"),
                        leftIndent=10, rightIndent=10, spaceAfter=4,
                    )
                    _spot_header_style = ParagraphStyle(
                        "SpotlightHeader", parent=styles["Normal"],
                        fontName="Helvetica-Bold", fontSize=9,
                        leading=12, textColor=colors.HexColor("#7C2D12"),
                        leftIndent=10, spaceAfter=4,
                    )
                    _spot_rows = [[Paragraph("⚡ Smart Variance Spotlight", _spot_header_style)]]
                    for _ln in _spot_lines:
                        _spot_rows.append([Paragraph("• " + _ln, _spot_para_style)])
                    _spot_tbl = Table(_spot_rows, colWidths=[520])
                    _spot_tbl.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF7ED")),
                        ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#F59E0B")),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ("LEFTPADDING", (0, 0), (-1, -1), 4),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]))
                    elements.append(KeepTogether([_spot_tbl, Spacer(1, 8)]))

                # v211.9 (16/05/2026) — "Best / Worst MTD" highlighter bar.
                # User-approved enhancement: above the Targets table, render a
                # one-line callout showing the leader + laggard branch this
                # month so directors get the headline narrative in one glance
                # before they read any rows. Only meaningful when 2+ branches
                # are in scope (single-branch reports = nothing to compare).
                try:
                    _br_t = (targets_data or {}).get("branches") or []
                    _candidates = []
                    # pt.453 — when the report covers a chosen range (DTD present) the leader / laggard is judged on
                    # THAT range, not on the month-to-date of the last day.
                    _lead_key = "dtd" if t_dtd else "mtd"
                    for _br in _br_t:
                        _bm = (_br.get(_lead_key) or _br.get("mtd") or {})
                        _s = (_bm.get("sales") or {})
                        _g = (_bm.get("gp") or {})
                        _name = _br.get("branch") or _br.get("name") or ""
                        _s_pct = _s.get("achievement_pct")
                        _g_pct = _g.get("achievement_pct")
                        # GP-only or Sales-only branches: use whichever pct
                        # exists; "worst of" otherwise so the laggard surfaces
                        # honestly (matches the vs-Pace classifier).
                        _pcts = [p for p in (_s_pct, _g_pct) if isinstance(p, (int, float)) and p > 0]
                        if not _pcts or not _name:
                            continue
                        _candidates.append((_name, min(_pcts), _s_pct or 0, _g_pct or 0))
                    if len(_candidates) >= 2:
                        _candidates.sort(key=lambda x: x[1])
                        _worst = _candidates[0]
                        _best = _candidates[-1]
                        # Build a soft-tinted call-out. "▲" + green for leader,
                        # "▼" + red for laggard. Truncate long branch names so
                        # the line never overflows the page.
                        def _fmt_cand(prefix, glyph, color, cand):
                            n = (cand[0] or "").upper()[:18]
                            return (f'<font color="{color}"><b>{glyph} {prefix}: {n}</b></font> '
                                    f'<font color="#374151">(Sales {cand[2]:.1f}% · GP {cand[3]:.1f}%)</font>')
                        callout = (
                            _fmt_cand("Leader", "▲", "#0F766E", _best)
                            + '  &nbsp; · &nbsp;  '
                            + _fmt_cand("Trailing", "▼", "#B91C1C", _worst)
                            + ('  <font color="#6B7280" size="7">— on the selected period (DTD)</font>' if _lead_key == "dtd" else '')
                        )
                        elements.append(Paragraph(
                            callout,
                            ParagraphStyle("BestWorstBar", parent=styles["Normal"],
                                           fontSize=9, alignment=0, leading=12,
                                           backColor=colors.HexColor("#FEF9F0"),
                                           borderColor=colors.HexColor("#E5E7EB"),
                                           borderWidth=0.5, borderPadding=6,
                                           spaceBefore=2, spaceAfter=6),
                        ))
                except Exception as _bwerr:
                    logger.warning(f"export-report: best/worst bar failed: {_bwerr}")

                elements.append(tgt_table)
                # Footnote explaining what "vs Pace" means so the report
                # remains self-contained when forwarded by email.
                # pt.453 — cross-month range: say exactly how the DTD target was built (each month × its own days).
                _dtd_days = t_totals.get("dtd_days") or {}
                if t_dtd and _dtd_days.get("months"):
                    _parts = " + ".join(
                        f"{m['label']} × {m['days']}/{m['days_in_month']}" for m in _dtd_days["months"]
                    )
                    _d1 = "/".join(reversed((t_dtd_label.split(" → ")[0] or "").split("-")))
                    _d2 = "/".join(reversed((t_dtd_label.split(" → ")[-1] or "").split("-")))
                    elements.append(Paragraph(
                        f"<i>DTD = {_d1} → {_d2} ({_dtd_days.get('total', 0)} days). Target = {_parts} — each month's "
                        f"target pro-rated by its own days in the range; actual = every day of the range. "
                        f"MTD = {t_totals.get('mtd_label') or 'the month of the last day'} to date.</i>",
                        ParagraphStyle("DtdFoot", parent=styles["Normal"], fontSize=7,
                                       textColor=colors.HexColor("#6B7280"), spaceBefore=2, spaceAfter=0)
                    ))
                elements.append(Paragraph(
                    "<i>vs Pace = worst of (Sales %, GP %) − elapsed-days pace. "
                    "▲ green = ahead, amber = on track, ▼ red = behind schedule.</i>",
                    ParagraphStyle("PaceFoot", parent=styles["Normal"], fontSize=7,
                                   textColor=colors.HexColor("#6B7280"),
                                   spaceBefore=2, spaceAfter=4)
                ))
                elements.append(Spacer(1, 8))

                # 6-Month Achievement % sparklines — user explicitly asked
                # for these to show "trending up or down" at a glance.
                # Six months exposes seasonality (Ramadan / DSF / DSS).
                # Each row is one metric (MTD Sales, MTD GP, YTD Sales,
                # YTD GP); each row has N % cells + an inline sparkline.
                hist = target_history or []
                if len(hist) >= 2:
                    from reportlab.graphics.shapes import Drawing, Line, Circle, String, Rect
                    # hist[0] = current, hist[-1] = oldest. Reverse so
                    # left→right is oldest→newest.
                    hist_ordered = list(reversed(hist))
                    n_months = len(hist_ordered)
                    month_labels_short = [
                        f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][h['month']-1]} {str(h['year'])[-2:]}"
                        for h in hist_ordered
                    ]

                    def _pct_of(h_entry, period_key, metric_key):
                        totals = ((h_entry.get("data") or {}).get("totals") or {})
                        m = (totals.get(period_key) or {})
                        v = (m.get(metric_key) or {})
                        return float(v.get("achievement_pct") or 0)

                    def _spark(values: list[float]) -> Drawing:
                        """Variable-length sparkline. Wider (120px) to
                        keep 6 monthly data points readable. Last point
                        drawn larger so current value visually pops; line
                        colour reflects overall direction (first→last)."""
                        w, h = 120.0, 22.0
                        d = Drawing(w, h)
                        n = len(values)
                        if n < 2:
                            return d
                        max_v = max(values) or 1
                        pts = []
                        for i, v in enumerate(values):
                            px = (i / (n - 1)) * (w - 4) + 2
                            py = (v / max_v) * (h - 4) + 2 if max_v > 0 else 2
                            pts.append((px, py))
                        delta = values[-1] - values[0]
                        if delta > 0.5:
                            line_color = colors.HexColor("#16A34A")
                        elif delta < -0.5:
                            line_color = colors.HexColor("#DC2626")
                        else:
                            line_color = colors.HexColor("#6B7280")
                        for i in range(n - 1):
                            x1, y1 = pts[i]
                            x2, y2 = pts[i + 1]
                            d.add(Line(x1, y1, x2, y2, strokeColor=line_color, strokeWidth=1.5))
                        for i, (px, py) in enumerate(pts):
                            r = 2.6 if i == n - 1 else 1.4
                            d.add(Circle(px, py, r, fillColor=line_color, strokeColor=colors.white, strokeWidth=0.5))
                        return d

                    spark_head = ParagraphStyle("SparkHead", parent=styles["Normal"], fontSize=7, fontName="Helvetica-Bold", textColor=colors.HexColor("#FFFFFF"), alignment=1)
                    spark_label = ParagraphStyle("SparkLabel", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=0)
                    spark_value = ParagraphStyle("SparkValue", parent=styles["Normal"], fontSize=7, textColor=colors.HexColor("#1A1A2E"), alignment=2)

                    spark_rows = [
                        [Paragraph("Metric", spark_head)] +
                        [Paragraph(lbl, spark_head) for lbl in month_labels_short] +
                        [Paragraph("Trend", spark_head)]
                    ]
                    spark_combos = [
                        ("MTD Sales", "mtd", "sales"),
                        ("MTD GP", "mtd", "gp"),
                        ("YTD Sales", "ytd", "sales"),
                        ("YTD GP", "ytd", "gp"),
                    ]
                    for label, pk, mk in spark_combos:
                        vals = [_pct_of(h, pk, mk) for h in hist_ordered]
                        if not any(v > 0 for v in vals):
                            continue
                        row = [Paragraph(label, spark_label)]
                        for v in vals:
                            row.append(Paragraph(f"{v:.1f}%", spark_value))
                        row.append(_spark(vals))
                        spark_rows.append(row)

                    if len(spark_rows) > 1:
                        # v213.80 — Match width of the consolidated Targets
                        # table above (510pt = full A4 content width @ 15mm
                        # margins). Previously the spark table was ~270pt
                        # which made it look like a stunted child of the
                        # bigger table directly above it. User feedback:
                        # "every thing should as same width".
                        TOTAL_W = 510.0
                        label_w = 70.0
                        spark_w = 150.0
                        per_month = (TOTAL_W - label_w - spark_w) / n_months
                        col_widths = [label_w] + [per_month] * n_months + [spark_w]
                        spark_table = Table(spark_rows, colWidths=col_widths)
                        spark_table.setStyle(TableStyle([
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#374151")),
                            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#374151")),
                            ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E5E7EB")),
                            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                            ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ]))
                        elements.append(Paragraph(f"{n_months}-Month Achievement Trend", ParagraphStyle("Sub", parent=styles["Normal"], fontSize=10, fontName="Helvetica-Bold", spaceBefore=4, spaceAfter=4, textColor=colors.HexColor("#374151"))))
                        elements.append(spark_table)
                        elements.append(Spacer(1, 8))

                # Per-branch Targets — Sales & GP Achievement (mirrors the
                # consolidated layout above so the user sees, for each branch,
                # the same Sales Actual / Sales Target / Sales % / GP Actual /
                # GP Target / GP % breakdown — not just the 4 percentages.
                # v211.2 (16/05/2026): User explicitly asked "if select all
                # branches or only 2 or 3 branches, i need to know the
                # targets - sales and achievement" — they want absolute
                # values per branch, not only percentages.
                br_targets = (targets_data or {}).get("branches") or []
                if len(br_targets) > 1:
                    # v213.80 — Build the heading as a flowable but DON'T
                    # append it yet — it must be glued to the first branch
                    # table via KeepTogether so the heading never gets
                    # orphaned at the bottom of a page (user complaint:
                    # "see branch wise target heading is different page").
                    br_section_head = Paragraph(
                        "Branch-wise Targets — Sales & GP Achievement",
                        ParagraphStyle("BrTgtHead", parent=styles["Normal"],
                                       fontSize=10, fontName="Helvetica-Bold",
                                       spaceBefore=4, spaceAfter=4,
                                       textColor=colors.HexColor("#8B1A3A"))
                    )
                    br_name_style = ParagraphStyle(
                        "BrTgtName", parent=styles["Normal"], fontSize=9,
                        fontName="Helvetica-Bold",
                        textColor=colors.HexColor("#FFFFFF"), alignment=0,
                    )
                    for _br_idx, br in enumerate(br_targets):
                        # v213.73 — Surface DTD on the per-branch table too
                        # (was previously only MTD + YTD which made the
                        # branch-wise table inconsistent with the
                        # consolidated DTD/MTD/YTD table at the top).
                        bd = br.get("dtd") or {}
                        bds = bd.get("sales") or {}
                        bdg = bd.get("gp") or {}
                        bm = br.get("mtd") or {}
                        by = br.get("ytd") or {}
                        bms = bm.get("sales") or {}
                        bmg = bm.get("gp") or {}
                        bys = by.get("sales") or {}
                        byg = by.get("gp") or {}
                        # Skip rendering a branch that has no targets and no
                        # actuals — keeps the report compact.
                        _has_data = any([
                            (bds.get('target') or 0) > 0, (bds.get('actual') or 0) > 0,
                            (bdg.get('target') or 0) > 0, (bdg.get('actual') or 0) > 0,
                            (bms.get('target') or 0) > 0, (bms.get('actual') or 0) > 0,
                            (bmg.get('target') or 0) > 0, (bmg.get('actual') or 0) > 0,
                            (bys.get('target') or 0) > 0, (bys.get('actual') or 0) > 0,
                            (byg.get('target') or 0) > 0, (byg.get('actual') or 0) > 0,
                        ])
                        if not _has_data:
                            continue
                        # Build an 8-column table per branch with a branch-name
                        # banner row + header row + MTD + YTD.
                        br_name = (br.get('branch') or '').title() or 'Branch'
                        per_rows = [
                            # Branch banner — spans all 8 columns
                            [Paragraph(br_name, br_name_style)] + [""] * 7,
                            # Column header row (reuses the consolidated styles)
                            [
                                Paragraph("Period", tgt_head_style),
                                Paragraph("Sales Actual (AED)", tgt_head_style),
                                Paragraph("Sales Target (AED)", tgt_head_style),
                                Paragraph("Sales %", tgt_head_style),
                                Paragraph("GP Actual (AED)", tgt_head_style),
                                Paragraph("GP Target (AED)", tgt_head_style),
                                Paragraph("GP %", tgt_head_style),
                                Paragraph("vs Pace", tgt_head_style),
                            ],
                        ]
                        br_tier_meta_rows: list = []  # (row_idx, sales_tier, gp_tier, delta_tier)
                        # v213.73 — DTD row now rendered first when present
                        # (partial-range exports get DTD/MTD/YTD; full-month
                        # exports skip DTD because `dtd` is absent).
                        period_iter = []
                        if bd:
                            # v213.78 — User explicitly does NOT want a date
                            # appended to the DTD label. Always render "DTD"
                            # only; the report header carries the actual
                            # selected date range.
                            period_iter.append(("DTD", bds, bdg, "dtd"))
                        period_iter.append(("MTD", bms, bmg, "mtd"))
                        period_iter.append(("YTD", bys, byg, "ytd"))
                        for label, s, g, period_key in period_iter:
                            # Skip empty halves (e.g. brand-new branch w/o YTD)
                            if not (s or g):
                                continue
                            _per_delta_para, _per_delta_tier = _delta_paragraph(s, g, period_key)
                            per_rows.append([
                                Paragraph(f"<b>{label}</b>", tgt_label_style),
                                Paragraph(_fmt_pdf(s.get('actual') or 0), tgt_value_style_sm),
                                Paragraph(_fmt_pdf(s.get('target') or 0), tgt_value_style_sm),
                                Paragraph(_tgt_pct_cell(s), tgt_value_style),
                                Paragraph(_fmt_pdf(g.get('actual') or 0), tgt_value_style_sm),
                                Paragraph(_fmt_pdf(g.get('target') or 0), tgt_value_style_sm),
                                Paragraph(_tgt_pct_cell(g), tgt_value_style),
                                _per_delta_para,
                            ])
                            br_tier_meta_rows.append((
                                len(per_rows) - 1,
                                s.get("tier") or "red",
                                g.get("tier") or "red",
                                _per_delta_tier,
                            ))
                        if len(per_rows) <= 2:
                            continue  # only header rows, nothing to render
                        # v211.8: same column widths as the consolidated table
                        # so headers/values line up across the report.
                        per_table = Table(per_rows, colWidths=[44, 80, 80, 46, 80, 80, 42, 58])
                        per_style_cmds = [
                            # Branch banner row
                            ("SPAN", (0, 0), (-1, 0)),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
                            ("LEFTPADDING", (0, 0), (-1, 0), 8),
                            # Column header row
                            ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#8B1A3A")),
                            # Outer frame + interior
                            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#8B1A3A")),
                            ("INNERGRID", (0, 1), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                            ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ]
                        for r_idx, s_tier, g_tier, d_tier in br_tier_meta_rows:
                            per_style_cmds.append(("BACKGROUND", (3, r_idx), (3, r_idx), _tier_bg.get(s_tier, colors.white)))
                            per_style_cmds.append(("TEXTCOLOR", (3, r_idx), (3, r_idx), _tier_fg.get(s_tier, colors.black)))
                            per_style_cmds.append(("BACKGROUND", (6, r_idx), (6, r_idx), _tier_bg.get(g_tier, colors.white)))
                            per_style_cmds.append(("TEXTCOLOR", (6, r_idx), (6, r_idx), _tier_fg.get(g_tier, colors.black)))
                            # vs Pace cell — independent tier
                            per_style_cmds.append(("BACKGROUND", (7, r_idx), (7, r_idx), _tier_bg.get(d_tier, colors.white)))
                            per_style_cmds.append(("TEXTCOLOR", (7, r_idx), (7, r_idx), _tier_fg.get(d_tier, colors.black)))
                        per_table.setStyle(TableStyle(per_style_cmds))
                        # Keep each branch's mini-table glued together — never
                        # split the header from its MTD/YTD rows across a page.
                        # v213.80 — Also glue the SECTION HEADING ("Branch-wise
                        # Targets — Sales & GP Achievement") to the FIRST
                        # branch's table so the heading never strands at the
                        # bottom of a page with nothing under it.
                        if _br_idx == 0:
                            elements.append(KeepTogether(
                                [br_section_head, per_table, Spacer(1, 6)]
                            ))
                        else:
                            elements.append(KeepTogether([per_table, Spacer(1, 6)]))
                    elements.append(Spacer(1, 8))
        except Exception as _tgte:
            logger.warning(f"export-report: target section failed: {_tgte}")

        # pt.389 — Staff Targets & Schemes by Store (targets given to the sellers, summed per store, + scheme AED done)
        try:
            _st = staff_targets or {}
            if _st.get("stores"):
                _sh = ParagraphStyle("StHead", parent=styles["Normal"], fontSize=7.5, fontName="Helvetica-Bold", textColor=colors.white, alignment=1, leading=9)
                _sl = ParagraphStyle("StLbl", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold", textColor=colors.HexColor("#1A1A2E"), alignment=0)
                _sv = ParagraphStyle("StVal", parent=styles["Normal"], fontSize=7.5, textColor=colors.HexColor("#1A1A2E"), alignment=2, leading=9)
                _sp = ParagraphStyle("StPct", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold", alignment=1, leading=10)

                def _fmt0(v):
                    return f"{float(v or 0):,.0f}"

                def _pc(v):
                    if v is None:
                        return Paragraph("—", _sp), colors.white, colors.HexColor("#6B7280")
                    bg = colors.HexColor("#DCFCE7") if v >= 100 else colors.HexColor("#FEF3C7") if v >= 70 else colors.HexColor("#FEE2E2")
                    fg = colors.HexColor("#166534") if v >= 100 else colors.HexColor("#92400E") if v >= 70 else colors.HexColor("#991B1B")
                    return Paragraph(f"{v:.0f}", _sp), bg, fg  # pt.428 — header is "%", value carries no sign (159 fits, "159%" wrapped)

                st_rows = [[Paragraph(h, _sh) for h in ("Store", "Staff (with target)", "Sales Target", "Sales Actual", "%",
                                                           "GP Target", "GP Actual", "%", "Scheme Target", "Schemes Done", "New", "%")]]
                st_cmds = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")), ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#8B1A3A")),
                           ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
                for r in list(_st["stores"]) + [_st["total"]]:
                    is_tot = r["branch"] == "ALL STORES"
                    p1, b1, f1 = _pc(r.get("pct"))
                    p2, b2, f2 = _pc(r.get("gp_pct"))
                    p3, b3, f3 = _pc(r.get("scheme_pct"))
                    st_rows.append([Paragraph("<b>TOTAL</b>" if is_tot else r["branch"].title(), _sl),
                                    Paragraph(f"{r['staff_with_target']} / {r['staff']}", _sv),
                                    Paragraph((_fmt0(r["target"]) + ("*" if r.get("target_source") == "store" else "")) if r["target"] else "—", _sv), Paragraph(_fmt0(r["actual"]), _sv), p1,
                                    Paragraph(_fmt0(r["gp_target"]) if r["gp_target"] else "—", _sv), Paragraph(_fmt0(r["gp_actual"]), _sv), p2,
                                    Paragraph(_fmt0(r["scheme_target"]) if r["scheme_target"] else "—", _sv), Paragraph(_fmt0(r["scheme_actual"]), _sv),
                                    Paragraph(str(r["scheme_count"]), _sv), p3])
                    ri = len(st_rows) - 1
                    for ci, (bg, fg) in ((4, (b1, f1)), (7, (b2, f2)), (11, (b3, f3))):
                        st_cmds += [("BACKGROUND", (ci, ri), (ci, ri), bg), ("TEXTCOLOR", (ci, ri), (ci, ri), fg)]
                    if is_tot:
                        st_cmds += [("BACKGROUND", (0, ri), (3, ri), colors.HexColor("#F3F4F6")), ("BACKGROUND", (5, ri), (6, ri), colors.HexColor("#F3F4F6")),
                                    ("BACKGROUND", (8, ri), (10, ri), colors.HexColor("#F3F4F6")), ("LINEABOVE", (0, ri), (-1, ri), 1, colors.HexColor("#8B1A3A"))]
                st_table = Table(st_rows, colWidths=[56, 38, 54, 54, 30, 50, 50, 30, 50, 50, 28, 30], repeatRows=1)
                st_table.setStyle(TableStyle(st_cmds))
                _pr = _st.get("proration")
                _note = ("Targets are the figures given to each seller in Set Targets, summed per store" +
                         (f" and pro-rated to the selected dates (× {float(_pr):.3f} of the month)" if _pr and abs(float(_pr) - 1.0) > 0.001 else "") +
                         ". All figures in whole AED. Schemes Done = sum of the monthly instalment (Inst. Amt.) of schemes joined in the period; Pending / Fund Withdraw / Fund Transfer are not counted." +
                         (" * Sales Target and Sales Actual are the store's own figures from Branch-wise Targets (its sellers have GP targets only), so the Sales % matches that table." if _st.get("store_sales_target") else ""))
                elements.extend(_landscape([KeepTogether([
                    Paragraph("Staff Targets &amp; Schemes by Store", section_style),
                    Paragraph(_note, ParagraphStyle("StNote", parent=styles["Normal"], fontSize=7.5, textColor=colors.HexColor("#6B7280"), spaceAfter=4)),
                    st_table, Spacer(1, 10)])], _LANDSCAPE_W))
        except Exception as _ste:
            logger.warning(f"export-report: staff-target/scheme section failed: {_ste}")

        # 6-Month Turnover Trend sparkline
        # v213.39 (20/05/2026): when a branch / article filter is active and
        # the caller has computed an additional `monthly_trend_group` for
        # the WHOLE-COMPANY scope, we draw BOTH curves so directors can
        # see their slice (maroon) against the group benchmark (muted grey)
        # at a glance — no need to download the all-branches PDF too.
        trend = monthly_trend or []
        trend_g = monthly_trend_group or []
        has_dual = (
            bool(trend_g)
            and len(trend_g) == len(trend)
            and any((p.get('value') or 0) > 0 for p in trend_g)
        )
        if trend and any((p.get('value') or 0) > 0 for p in trend):
            try:
                from reportlab.graphics.shapes import Drawing, String, Line, Circle, Rect
                from reportlab.graphics.charts.linecharts import HorizontalLineChart
                # Compute combined min/max so both curves share the same Y axis
                all_vals = [p.get('value') or 0 for p in trend]
                if has_dual:
                    all_vals += [p.get('value') or 0 for p in trend_g]
                max_val = max(all_vals) or 1
                min_val = min(all_vals)
                # Build using primitive shapes for better typographic control
                # v213.81 — Drawing widened to 510pt (full A4 content width)
                # so the 6-Month Turnover Trend lines up with the targets
                # table and 3-Month Achievement Trend above it (user
                # complaint: "6 MONTH TURNOVER TREND GRAND IS NOT EXTEND
                # TO LIKE OTHER").
                td = Drawing(510, 120)
                title_text = "6-Month Turnover Trend"
                if has_dual:
                    # Hint that the chart now has 2 lines
                    title_text = "6-Month Turnover Trend — your scope vs group"
                td.add(String(255, 102, title_text, textAnchor="middle", fontName="Helvetica-Bold", fontSize=11, fillColor=colors.HexColor("#1A1A2E")))
                # Plot area — scaled to the new 510pt drawing width
                ox, oy, ow, oh = 30, 20, 450, 65
                # Baseline
                td.add(Line(ox, oy, ox + ow, oy, strokeColor=colors.HexColor("#E5E7EB"), strokeWidth=0.5))
                td.add(Line(ox, oy + oh, ox + ow, oy + oh, strokeColor=colors.HexColor("#F3F4F6"), strokeWidth=0.5, strokeDashArray=[2, 2]))
                n = len(trend)
                step = ow / max(n - 1, 1)
                span = (max_val - min_val) or max_val or 1

                # ----- group benchmark line (drawn FIRST so it sits behind
                #       the user's filtered line which is the focal point)
                if has_dual:
                    g_pts = []
                    for i, p in enumerate(trend_g):
                        v = p.get('value') or 0
                        px = ox + i * step
                        py = oy + ((v - min_val) / span) * oh
                        g_pts.append((px, py, v))
                    for i in range(len(g_pts) - 1):
                        x1, y1, _ = g_pts[i]
                        x2, y2, _ = g_pts[i + 1]
                        td.add(Line(x1, y1, x2, y2, strokeColor=colors.HexColor("#94A3B8"), strokeWidth=1.4, strokeDashArray=[3, 2]))
                    for (px, py, v) in g_pts:
                        td.add(Circle(px, py, 1.8, fillColor=colors.HexColor("#94A3B8"), strokeColor=colors.white, strokeWidth=0.6))

                # ----- user's filtered line (the focal curve)
                pts = []
                for i, p in enumerate(trend):
                    v = p.get('value') or 0
                    px = ox + i * step
                    py = oy + ((v - min_val) / span) * oh
                    pts.append((px, py, v))
                # Draw connected line segments
                for i in range(len(pts) - 1):
                    x1, y1, _ = pts[i]
                    x2, y2, _ = pts[i + 1]
                    td.add(Line(x1, y1, x2, y2, strokeColor=colors.HexColor("#8B1A3A"), strokeWidth=1.8))
                # Dots + value labels + month labels
                for i, (px, py, v) in enumerate(pts):
                    td.add(Circle(px, py, 2.5, fillColor=colors.HexColor("#8B1A3A"), strokeColor=colors.white, strokeWidth=1))
                    # Value label above point (compact format)
                    vl = f"{v/1_000_000:.1f}M" if v >= 1_000_000 else (f"{v/1_000:.0f}K" if v >= 1000 else f"{v:.0f}")
                    td.add(String(px, py + 6, vl, textAnchor="middle", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#6B7280")))
                    # Month label below baseline
                    td.add(String(px, oy - 10, trend[i].get('label', ''), textAnchor="middle", fontName="Helvetica", fontSize=8, fillColor=colors.HexColor("#111827")))
                # MoM delta badge — always reflects the filtered (user) curve
                if len(trend) >= 2:
                    prev, curr = trend[-2].get('value') or 0, trend[-1].get('value') or 0
                    if prev > 0:
                        delta_pct = ((curr - prev) / prev) * 100
                        sign = "+" if delta_pct >= 0 else "-"
                        color = colors.HexColor("#10B981") if delta_pct >= 0 else colors.HexColor("#DC2626")
                        td.add(String(ox + ow, 102, f"MoM {sign}{abs(delta_pct):.1f}%", textAnchor="end", fontName="Helvetica-Bold", fontSize=10, fillColor=color))
                # ----- legend (only when both lines are drawn) — left edge
                if has_dual:
                    leg_x = ox
                    leg_y = oy - 22
                    # Filtered swatch (solid maroon)
                    td.add(Line(leg_x, leg_y, leg_x + 16, leg_y, strokeColor=colors.HexColor("#8B1A3A"), strokeWidth=1.8))
                    td.add(Circle(leg_x + 8, leg_y, 1.8, fillColor=colors.HexColor("#8B1A3A"), strokeColor=colors.white, strokeWidth=0.6))
                    td.add(String(leg_x + 22, leg_y - 2, "Your filter", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#4B5563")))
                    # Group benchmark swatch (dashed grey)
                    leg2_x = leg_x + 90
                    td.add(Line(leg2_x, leg_y, leg2_x + 16, leg_y, strokeColor=colors.HexColor("#94A3B8"), strokeWidth=1.4, strokeDashArray=[3, 2]))
                    td.add(Circle(leg2_x + 8, leg_y, 1.6, fillColor=colors.HexColor("#94A3B8"), strokeColor=colors.white, strokeWidth=0.6))
                    td.add(String(leg2_x + 22, leg_y - 2, "Group benchmark", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#4B5563")))
                elements.append(td)
                elements.append(Spacer(1, 8))
            except Exception as _se:
                logger.warning(f"Trend sparkline build failed, continuing: {_se}")

        # Branch Contribution Doughnut Chart (sales % by branch)
        if branches and len(branches) > 0:
            try:
                from reportlab.graphics.shapes import Drawing, String
                from reportlab.graphics.charts.piecharts import Pie
                # Sort by sales desc for consistent color mapping
                # pt.431 — branch rows carry net_amount / sales_amount (never total_sales), so the chart had been silently skipped
                def _br_sales(b):
                    return float(b.get('total_sales') or b.get('net_amount') or b.get('sales_amount') or 0)
                br_sorted = sorted(
                    [b for b in branches if _br_sales(b) > 0],
                    key=lambda x: -_br_sales(x)
                )
                if br_sorted:
                    total_br_sales = sum(_br_sales(b) for b in br_sorted) or 1
                    palette = [
                        colors.HexColor("#8B1A3A"),
                        colors.HexColor("#D4A017"),
                        colors.HexColor("#7C3AED"),
                        colors.HexColor("#0EA5E9"),
                        colors.HexColor("#10B981"),
                        colors.HexColor("#F97316"),
                        colors.HexColor("#64748B"),
                    ]
                    d = Drawing(520, 170)
                    # Title on the drawing
                    d.add(String(260, 155, "Branch Contribution (by Sales)", textAnchor="middle", fontName="Helvetica-Bold", fontSize=11, fillColor=colors.HexColor("#1A1A2E")))

                    pie = Pie()
                    pie.x = 60
                    pie.y = 15
                    pie.width = 125
                    pie.height = 125
                    pie.data = [_br_sales(b) for b in br_sorted]
                    pie.labels = None  # we'll build a custom legend
                    pie.simpleLabels = 1
                    pie.sideLabels = 0
                    pie.slices.strokeColor = colors.white
                    pie.slices.strokeWidth = 2
                    for i, _ in enumerate(br_sorted):
                        pie.slices[i].fillColor = palette[i % len(palette)]
                    # Create the doughnut hole effect with an inner circle
                    from reportlab.graphics.shapes import Circle
                    d.add(pie)
                    d.add(Circle(pie.x + pie.width/2, pie.y + pie.height/2, 32, fillColor=colors.white, strokeColor=colors.white))

                    # Manual legend on the right: color swatch + branch name + share %
                    from reportlab.graphics.shapes import Rect, Image as _DImage
                    from reportlab.pdfbase.pdfmetrics import stringWidth as _lsw
                    legend_x = 220
                    legend_y = 130
                    for i, b in enumerate(br_sorted):
                        share = (_br_sales(b) / total_br_sales * 100) if total_br_sales else 0
                        yy = legend_y - i * 18
                        d.add(Rect(legend_x, yy, 12, 12, fillColor=palette[i % len(palette)], strokeColor=palette[i % len(palette)]))
                        _lx = legend_x + 18
                        _pre = f"{b.get('branch','')}  —  "
                        _post = f"{_fmt_pdf(_br_sales(b))}  ({share:.1f}%)"
                        d.add(String(_lx, yy + 2, _pre, fontName="Helvetica", fontSize=9, fillColor=colors.HexColor("#111827")))
                        _gx = _lx + _lsw(_pre, "Helvetica", 9)
                        _glyph = _dirham_flat()
                        if _glyph is not None:  # pt.431 — Dirham glyph in the chart label (inline images in Drawings have no alpha → pre-flattened on white)
                            d.add(_DImage(_gx, yy + 2, 7.3, 6.3, _glyph))
                            _gx += 7.3 + 2
                        else:
                            d.add(String(_gx, yy + 2, "AED ", fontName="Helvetica", fontSize=9, fillColor=colors.HexColor("#111827")))
                            _gx += _lsw("AED ", "Helvetica", 9)
                        d.add(String(_gx, yy + 2, _post, fontName="Helvetica", fontSize=9, fillColor=colors.HexColor("#111827")))
                    elements.append(d)
                    elements.append(Spacer(1, 10))
            except Exception as _ce:
                logger.warning(f"Donut chart build failed, continuing: {_ce}")

        # v238 (06/2026) — user asked Branch-wise Performance to sit right after
        # the 6-Month Turnover Trend (i.e. BEFORE Gold Making Discount) so
        # leadership sees each branch's contribution without scrolling to p.3.
        # Wrapped in its own try/except so a failure here can never skip the
        # Gold Making Discount / Top-5 sections that follow.
        try:
            if branches:
                _bw_block = [Paragraph("Branch-wise Performance", section_style)]
                _bw_num_days = kpi.get("num_data_days", 1) or 1
                # Branch name as a wrapping Paragraph so long names like
                # "SILVER-MUSSAFAH" no longer overflow into the Sales column.
                _bw_name_style = ParagraphStyle("BwName", parent=styles["Normal"], fontSize=8, leading=9, textColor=colors.HexColor("#111827"))
                # "Metal Wt" (not "Gold Wt"): the silver store reports SILVER
                # grams here, not gold — flagged with "(Ag)" per user correction.
                # pt.466 — silver (SJW/SA/SCSB) sold at a GOLD store during occasions is
                # no longer clubbed into that store's metal weight: gold/studded grams
                # first, silver grams on their own "+ … Ag" line.
                bw_data = [["Branch", _hdr("Sales Net (AED)", 8, 2), _hdr("GP (AED)", 8, 2), "GP%", "Metal Wt", _hdr("Studded (AED)", 8, 2), "Bills", "Staff", _hdr("Avg/Day (AED)", 8, 2)]]
                _bw_wt_style = ParagraphStyle("BwWt", parent=styles["Normal"], fontSize=8, leading=9, alignment=2, textColor=colors.HexColor("#111827"))
                for b in branches:
                    b_sales = b.get("net_amount", b.get("sales_amount", 0))
                    b_profit = b.get("profit", 0)
                    margin = f"{(b_profit / b_sales * 100):.1f}%" if b_sales > 0 else "0%"
                    _bname = str(b.get("branch", ""))
                    _wt_txt = _metal_wt_cell(b.get("gross_wt", 0), b.get("silver_wt", 0), _bw_wt_style)
                    bw_data.append([
                        Paragraph(_bname, _bw_name_style),
                        _dh_cell(b_sales, size=8),
                        _dh_cell(b_profit, size=8),
                        margin,
                        _wt_txt,
                        _dh_cell(b.get("studded_value", 0), size=8),
                        str(b.get("bills", 0)),
                        str(b.get("salespeople_count", 0)),
                        _dh_cell(b_sales / _bw_num_days, size=8),
                    ])
                t_bw = Table(bw_data, colWidths=[88, 66, 54, 32, 70, 54, 26, 30, 58], repeatRows=1)
                t_bw.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#374151")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (0, -1), "LEFT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (0, -1), 4),
                    ("RIGHTPADDING", (0, 0), (0, -1), 2),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9FB")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                _bw_block.append(t_bw)
                elements.extend(_landscape(_bw_block, _LANDSCAPE_W))  # pt.431 — 9 columns → own landscape page
        except Exception as _bwe:
            logger.warning(f"Branch-wise Performance (moved) build failed, continuing: {_bwe}")

        # v212.0 (16/05/2026) — Gold Making Discount section.
        # v213.3 (18/05/2026): skipped in lite mode — per-branch tables ~
        # double PDF build time on Render free-tier. Headline % still
        # on the cover chip.
        try:
            gmd_payload = {} if lite else ((kpi.get("gold_making_discount") or {}) if isinstance(kpi, dict) else {})
            if gmd_payload.get("available"):
                combined = gmd_payload.get("combined") or {}
                by_article = gmd_payload.get("by_article") or {}
                by_branch_gmd = gmd_payload.get("by_branch") or []

                tier_bg = {"green": colors.HexColor("#DCFCE7"),
                           "amber": colors.HexColor("#FEF3C7"),
                           "red":   colors.HexColor("#FEE2E2")}
                tier_fg = {"green": colors.HexColor("#15803D"),
                           "amber": colors.HexColor("#B45309"),
                           "red":   colors.HexColor("#B91C1C")}

                # v212.0 (16/05/2026): the per-row tier colour MUST live on
                # the Paragraph itself — ReportLab's TableStyle TEXTCOLOR
                # command is overridden by a Paragraph's own textColor, so
                # plain BACKGROUND-only highlighting leaves the % text in
                # default black. Generate per-tier ParagraphStyles upfront.
                def _pct_style(t):
                    return ParagraphStyle(
                        f"GmdPct_{t}", parent=styles["Normal"], fontSize=9,
                        fontName="Helvetica-Bold", alignment=1,
                        textColor=tier_fg.get(t, colors.HexColor("#1A1A2E")),
                    )
                pct_style_by_tier = {t: _pct_style(t) for t in ("green", "amber", "red", "unknown")}

                # v213.81 — Move the section title INTO the KeepTogether block
                # too. Previously the title was appended directly, then the
                # body was wrapped in KeepTogether — Reportlab placed the
                # title at the bottom of one page and bumped the entire body
                # to the next, exactly the orphan-heading bug the user
                # screenshotted ("ONLY GOLD MAKING DISCOUNT HEAD IS IN
                # DIFFRENT PAGE AND THE CONTENTS IN DIFFERENT PAGE WHY").
                gmd_title = Paragraph("Gold Making Discount", section_style)
                # Inline note explaining the formula so the report is self-documenting.
                gmd_caption = Paragraph(
                    "<i>Discount = Making Amt. − Collected Making Amount &nbsp; · &nbsp; "
                    f"Discount % = Discount / Making Amt. &nbsp; · &nbsp; "
                    f"GP% = Making Profit / Net Sales (same as the app) &nbsp; · &nbsp; "
                    f"Thresholds: <font color=\"#15803D\">≤ 30%</font> healthy, "
                    f"<font color=\"#B45309\">30–50%</font> watch, "
                    f"<font color=\"#B91C1C\">≥ 50%</font> alert</i>",
                    ParagraphStyle("GmdNote", parent=styles["Normal"], fontSize=8,
                                   textColor=colors.HexColor("#6B7280"),
                                   spaceBefore=0, spaceAfter=4, leading=10)
                )
                # v213.80 — Defer appending the caption AND the roll_table.
                # Instead, accumulate them in `_gmd_block` and emit the
                # whole Gold Making Discount section (caption + roll-up +
                # per-branch breakdown) inside a single KeepTogether so it
                # never splits across pages (user complaint: "even gold
                # discount is in 2 different page why split").
                _gmd_block: list = [gmd_title, gmd_caption]

                head = ParagraphStyle("GmdHead", parent=styles["Normal"], fontSize=9,
                                      fontName="Helvetica-Bold",
                                      textColor=colors.HexColor("#FFFFFF"), alignment=1)
                label = ParagraphStyle("GmdLabel", parent=styles["Normal"], fontSize=9,
                                       fontName="Helvetica-Bold",
                                       textColor=colors.HexColor("#111827"), alignment=0)
                val = ParagraphStyle("GmdVal", parent=styles["Normal"], fontSize=8,
                                     fontName="Helvetica-Bold",
                                     textColor=colors.HexColor("#1A1A2E"), alignment=2,
                                     leading=10)
                pct_style = ParagraphStyle("GmdPct", parent=styles["Normal"], fontSize=9,
                                           fontName="Helvetica-Bold", alignment=1)

                def _gmd_pct_cell(r: dict) -> str:
                    p = r.get("discount_pct")
                    return f"{p:.1f}%" if isinstance(p, (int, float)) else "—"

                def _gmd_pct_para(r: dict):
                    """Build the % cell as a Paragraph whose own textColor
                    matches the tier — bypasses ReportLab's quirk where a
                    Paragraph's textColor overrides TableStyle TEXTCOLOR."""
                    return Paragraph(
                        _gmd_pct_cell(r),
                        pct_style_by_tier.get(r.get("tier") or "unknown", pct_style),
                    )

                # v213.83 — Mini-spark for the 4-week Making % trend.
                # Renders a tiny 60×16pt drawing with a polyline + start/end
                # markers + a direction arrow chip. None values are bridged
                # with the previous value so the line remains continuous.
                # v213.232 — the active sparkline helper is now the MODULE-LEVEL
                # `_gmd_trend_spark` (top of file). This inner copy is retained but
                # renamed so it no longer shadows it as a function-local (which was
                # what broke the Slow-Pace section when this GMD block was skipped).
                def _gmd_trend_spark_legacy_unused(values: list):
                    try:
                        from reportlab.graphics.shapes import Drawing, PolyLine, Circle, Rect, String as _S
                        clean = [v for v in values if isinstance(v, (int, float))]
                        if len(clean) < 2:
                            return ""  # not enough data — empty cell
                        # Replace None with previous-or-first to keep line continuous
                        filled = []
                        last = clean[0]
                        for v in values:
                            if isinstance(v, (int, float)):
                                last = v
                            filled.append(last)
                        n = len(filled)
                        w, h = 60, 16
                        d = Drawing(w, h)
                        vmin, vmax = min(filled), max(filled)
                        rng = (vmax - vmin) or 1.0
                        pad_x, pad_y = 4, 3
                        plot_w, plot_h = w - 2 * pad_x, h - 2 * pad_y
                        # Polyline points
                        pts = []
                        for i, v in enumerate(filled):
                            x = pad_x + (i * plot_w / (n - 1))
                            y = pad_y + ((v - vmin) / rng) * plot_h
                            pts.extend([x, y])
                        # Direction: last - first
                        delta = filled[-1] - filled[0]
                        line_col = (colors.HexColor("#15803D") if delta > 0
                                     else (colors.HexColor("#B91C1C") if delta < 0
                                           else colors.HexColor("#6B7280")))
                        d.add(PolyLine(pts, strokeColor=line_col, strokeWidth=1.2))
                        # End-of-line marker
                        d.add(Circle(pts[-2], pts[-1], 1.4,
                                     fillColor=line_col, strokeColor=line_col))
                        # Direction arrow text at far-right (safe ASCII chars
                        # so Helvetica renders them properly — unicode ▲▼—
                        # render as garbage in stock fontsets).
                        arrow = "+" if delta > 0.3 else ("v" if delta < -0.3 else "=")
                        d.add(_S(w - 1, pad_y - 1, arrow,
                                 textAnchor="end", fontName="Helvetica-Bold",
                                 fontSize=7, fillColor=line_col))
                        return d
                    except Exception:
                        return ""



                # Roll-up table: Combined / GJW / GCGB
                # v213.82 — Switched the "Collected %" column to "Making %"
                # (the same KPI the mobile app's Gross Profit Breakdown
                # modal shows). Formula: making_pct = making_profit /
                # net_amount × 100, where making_profit = collected -
                # making_cost.
                roll_rows = [[
                    Paragraph("Scope", head),
                    Paragraph("Making Amt. (AED)", head),
                    Paragraph("Collected (AED)", head),
                    Paragraph("Discount (AED)", head),
                    Paragraph("GP%", head),
                    Paragraph("Discount %", head),
                ]]
                roll_tier_meta = []
                def _making_pct_cell(r: dict) -> str:
                    """Render the Making % cell mirroring the mobile app."""
                    mp = r.get("making_pct")
                    if mp is None:
                        return "—"
                    return f"{mp:.1f}%"
                def _push(scope_label, r):
                    if not r or not r.get("making_amount"):
                        return
                    roll_rows.append([
                        Paragraph(f"<b>{scope_label}</b>", label),
                        Paragraph(_fmt_pdf(r.get('making_amount') or 0), val),
                        Paragraph(_fmt_pdf(r.get('collected_making') or 0), val),
                        Paragraph(_fmt_pdf(r.get('discount_aed') or 0), val),
                        Paragraph(_making_pct_cell(r), pct_style),
                        _gmd_pct_para(r),
                    ])
                    roll_tier_meta.append((len(roll_rows) - 1, r.get("tier") or "amber"))
                _push("Combined (GJW + GCGB)", combined)
                _push("GJW — Gold Jewellery", by_article.get("GJW") or {})
                _push("GCGB — Coins & Bars",  by_article.get("GCGB") or {})

                roll_table = Table(roll_rows, colWidths=[130, 80, 80, 80, 70, 70])
                roll_style = [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                    # v213.81 — Force every header cell horizontally centered.
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
                # Highlight the discount % column (now col 5 — Collected % is col 4).
                for r_idx, t in roll_tier_meta:
                    roll_style.append(("BACKGROUND", (5, r_idx), (5, r_idx), tier_bg.get(t, colors.white)))
                    roll_style.append(("TEXTCOLOR",  (5, r_idx), (5, r_idx), tier_fg.get(t, colors.black)))
                roll_table.setStyle(TableStyle(roll_style))
                _gmd_block.append(roll_table)
                _gmd_block.append(Spacer(1, 6))

                # Per-branch breakdown — only when 2+ branches are in scope.
                # Otherwise the roll-up above already tells the full story.
                if len(by_branch_gmd) >= 2:
                    br_head = ParagraphStyle("GmdBrHead", parent=head, alignment=1)
                    # v213.83 — New "4-Wk Trend" column with mini-spark.
                    br_rows = [[
                        Paragraph("Branch", br_head),
                        Paragraph("Gold Disc %", br_head),
                        Paragraph("GJW Disc %", br_head),
                        Paragraph("GCGB Disc %", br_head),
                        Paragraph("GP%", br_head),
                        Paragraph("4-Wk Trend", br_head),
                        Paragraph("Discount (AED)", br_head),
                    ]]
                    br_tier_rows = []
                    for b in by_branch_gmd:
                        nm = (b.get("branch") or "").upper()
                        gjw = (b.get("gjw") or {})
                        gcgb = (b.get("gcgb") or {})
                        # v213.83 — Mini-spark for the last 4 weeks of
                        # Making %. None values become flat segments at
                        # the mid-line so missing-data branches still
                        # render a placeholder rather than crashing.
                        trend_arr = b.get("making_pct_4w") or []
                        spark = _gmd_trend_spark(trend_arr) if trend_arr else ""
                        br_rows.append([
                            Paragraph(f"<b>{nm}</b>", label),
                            _gmd_pct_para(b),
                            _gmd_pct_para(gjw),
                            _gmd_pct_para(gcgb),
                            Paragraph(_making_pct_cell(b), pct_style),
                            spark,
                            Paragraph(_fmt_pdf(b.get('discount_aed') or 0), val),
                        ])
                        br_tier_rows.append((
                            len(br_rows) - 1,
                            b.get("tier") or "amber",
                            gjw.get("tier") or "amber",
                            gcgb.get("tier") or "amber",
                        ))
                    # v213.83 — Tighten earlier columns to make room for
                    # the new 4-Wk Trend column (~60pt). Total still 510pt.
                    br_table = Table(br_rows, colWidths=[80, 60, 60, 65, 55, 95, 95])
                    br_style = [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
                        # v213.81 — Header row centered
                        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                        # v213.83 — Discount column moved to index 6 (was 5)
                        # after inserting the 4-Wk Trend sparkline at index 5.
                        ("ALIGN", (6, 1), (6, -1), "RIGHT"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                    for r_idx, t, t_gjw, t_gcgb in br_tier_rows:
                        br_style.append(("BACKGROUND", (1, r_idx), (1, r_idx), tier_bg.get(t, colors.white)))
                        br_style.append(("TEXTCOLOR",  (1, r_idx), (1, r_idx), tier_fg.get(t, colors.black)))
                        br_style.append(("BACKGROUND", (2, r_idx), (2, r_idx), tier_bg.get(t_gjw, colors.white)))
                        br_style.append(("TEXTCOLOR",  (2, r_idx), (2, r_idx), tier_fg.get(t_gjw, colors.black)))
                        br_style.append(("BACKGROUND", (3, r_idx), (3, r_idx), tier_bg.get(t_gcgb, colors.white)))
                        br_style.append(("TEXTCOLOR",  (3, r_idx), (3, r_idx), tier_fg.get(t_gcgb, colors.black)))
                    br_table.setStyle(TableStyle(br_style))
                    _gmd_block.append(br_table)
                    _gmd_block.append(Spacer(1, 10))
                # v213.80 — Emit the full Gold Making Discount section
                # (caption + roll-up + per-branch breakdown) as ONE
                # KeepTogether so it never splits across pages.
                if _gmd_block:
                    elements.append(KeepTogether(_gmd_block))
        except Exception as _gmd_err:
            logger.warning(f"Gold Making Discount section build failed, continuing: {_gmd_err}")

        # pt.294 — Studded Discount (mirrors the Gold Making Discount table) —
        # combined + per-article roll-up, then per-branch when 2+ stores are in scope.
        try:
            sd = {} if lite else ((kpi.get("studded_discount") or {}) if isinstance(kpi, dict) else {})
            if sd.get("available"):
                sd_head = ParagraphStyle("SdHead", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold",
                                         textColor=colors.white, alignment=1)
                sd_label = ParagraphStyle("SdLabel", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold",
                                          textColor=colors.HexColor("#111827"))
                sd_val = ParagraphStyle("SdVal", parent=styles["Normal"], fontSize=8, fontName="Helvetica-Bold",
                                        textColor=colors.HexColor("#1A1A2E"), alignment=2, leading=10)
                sd_pct = ParagraphStyle("SdPct", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold",
                                        alignment=1, textColor=colors.HexColor("#5B21B6"))

                def _p(v):
                    return f"{v:.1f}%" if isinstance(v, (int, float)) else "—"

                def _sd_row(scope_label, r):
                    return [
                        Paragraph(f"<b>{scope_label}</b>", sd_label),
                        Paragraph(_fmt_pdf(r.get("net_amount") or 0), sd_val),
                        Paragraph(_fmt_pdf(r.get("discount_aed") or 0), sd_val),
                        Paragraph(_p(r.get("discount_pct")), sd_pct),
                        Paragraph(_p(r.get("diamond_disc_pct")), sd_pct),
                        Paragraph(_p(r.get("mc_disc_pct")), sd_pct),
                        Paragraph(_p(r.get("gp_pct")), sd_pct),
                    ]

                _sd_block = [
                    Paragraph("Studded Discount", section_style),
                    Paragraph(
                        "<i>Discount % = Discount / Net Sales &nbsp; · &nbsp; "
                        "Diamond Disc % = (Diamond charge − collected) / Diamond charge (Diamond Jewellery) &nbsp; · &nbsp; "
                        "MC Disc % = Discount / Collected making (Polki &amp; Uncut) &nbsp; · &nbsp; GP% = Profit / Net Sales</i>",
                        ParagraphStyle("SdNote", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#6B7280"),
                                       spaceBefore=0, spaceAfter=4, leading=10)),
                ]
                hdr = [Paragraph(h, sd_head) for h in ("Scope", "Net Sales (AED)", "Discount (AED)", "Discount %", "Diamond Disc %", "MC Disc %", "GP%")]
                roll = [hdr, _sd_row("Combined (Studded)", sd.get("combined") or {})]
                for art_label, r in sorted((sd.get("by_article") or {}).items(), key=lambda kv: -(kv[1].get("net_amount") or 0)):
                    roll.append(_sd_row(art_label, r))
                sd_style = [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5B21B6")),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F3FF")]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
                t_sd = Table(roll, colWidths=[130, 80, 80, 60, 60, 50, 50])
                t_sd.setStyle(TableStyle(sd_style))
                _sd_block += [t_sd, Spacer(1, 6)]
                by_branch_sd = sd.get("by_branch") or []
                if len(by_branch_sd) >= 2:
                    br_hdr = [Paragraph(h, sd_head) for h in ("Branch", "Net Sales (AED)", "Discount (AED)", "Discount %", "Diamond Disc %", "MC Disc %", "GP%")]
                    br_rows = [br_hdr] + [_sd_row((b.get("branch") or "").upper(), b) for b in by_branch_sd]
                    t_sdb = Table(br_rows, colWidths=[130, 80, 80, 60, 60, 50, 50])
                    t_sdb.setStyle(TableStyle(sd_style))
                    _sd_block += [t_sdb, Spacer(1, 10)]
                elements.append(KeepTogether(_sd_block))
        except Exception as _sd_err:
            logger.warning(f"Studded Discount section build failed, continuing: {_sd_err}")

        # pt.294 — Walk-ins vs Bills, store-wise (same maths as the Walk-in Tracker:
        # conversion = actual bills ÷ walk-in groups logged). Right after the discount tables.
        try:
            ws = walkin_summary if (walkin_summary and not lite and walkin_summary.get("rows")) else None
            if ws:
                wi_head = ParagraphStyle("WiHead", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold",
                                         textColor=colors.white, alignment=1)
                wi_label = ParagraphStyle("WiLabel", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold",
                                          textColor=colors.HexColor("#111827"))
                wi_val = ParagraphStyle("WiVal", parent=styles["Normal"], fontSize=9, fontName="Helvetica-Bold",
                                        textColor=colors.HexColor("#1A1A2E"), alignment=1)

                def _wi_conv(r):
                    v = r.get("bill_conv_rate")
                    if r.get("bills_pending") or v is None:
                        return Paragraph("—", wi_val)
                    col = "#15803D" if v >= 60 else ("#B45309" if v >= 30 else "#B91C1C")
                    return Paragraph(f"<font color=\"{col}\">{v:.1f}%</font>", wi_val)

                single = bool(ws.get("single_day"))
                cols = ["Store", "Footfall", "Walk-in groups", "Bills", "Conversion", "Without bill"] + (["Peak hour"] if single else [])
                rows = [[Paragraph(c, wi_head) for c in cols]]
                for r in ws["rows"]:
                    line = [
                        Paragraph(f"<b>{r['branch']}</b>", wi_label),
                        Paragraph(str(r.get("footfall") or 0), wi_val),
                        Paragraph(str(r.get("groups") or 0), wi_val),
                        Paragraph("—" if r.get("bills_pending") else str(r.get("bills") or 0) + (f" <font color=\"#3B82F6\" size=\"7\">+{r['untracked']} untracked</font>" if r.get("untracked") else ""), wi_val),
                        _wi_conv(r),
                        Paragraph("—" if r.get("no_bill") is None else str(r["no_bill"]), wi_val),
                    ]
                    if single:
                        line.append(Paragraph(r.get("peak_hour") or "—", wi_val))
                    rows.append(line)
                tot = ws.get("totals") or {}
                tot_line = [
                    Paragraph("<b>All stores</b>", wi_label),
                    Paragraph(f"<b>{tot.get('footfall', 0)}</b>", wi_val),
                    Paragraph(f"<b>{tot.get('total_groups', 0)}</b>", wi_val),
                    Paragraph(f"<b>{tot.get('total_bills', 0)}</b>", wi_val),
                    _wi_conv({"bill_conv_rate": tot.get("bill_conv_rate"), "bills_pending": bool(tot.get("pending_periods"))}),
                    Paragraph(f"<b>{max((tot.get('total_groups', 0) or 0) - (tot.get('total_bills', 0) or 0), 0)}</b>", wi_val),
                ]
                if single:
                    tot_line.append(Paragraph("", wi_val))
                rows.append(tot_line)
                widths = [110, 65, 85, 70, 70, 70] + ([60] if single else [])
                t_wi = Table(rows, colWidths=widths, repeatRows=1)
                t_wi.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F0FDFA")]),
                    ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#CCFBF1")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]))
                _d1, _d2 = ws.get("date_from") or "", ws.get("date_to") or ""
                _fmt_d = lambda d: f"{d[8:10]}/{d[5:7]}/{d[0:4]}" if len(d) >= 10 else d  # noqa: E731
                span = _fmt_d(_d1) if single else f"{_fmt_d(_d1)} – {_fmt_d(_d2)}"
                elements.append(KeepTogether([
                    Paragraph("Walk-ins vs Bills — Store-wise", section_style),
                    Paragraph(
                        f"<i>{span} &nbsp; · &nbsp; Conversion = actual bills ÷ walk-in groups logged by the store &nbsp; · &nbsp; "
                        "Footfall = people in those groups &nbsp; · &nbsp; Without bill = groups that left without buying &nbsp; · &nbsp; "
                        "<font color=\"#15803D\">≥ 60%</font> strong, <font color=\"#B45309\">30–60%</font> watch, <font color=\"#B91C1C\">&lt; 30%</font> alert</i>",
                        ParagraphStyle("WiNote", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#6B7280"),
                                       spaceBefore=0, spaceAfter=4, leading=10)),
                    t_wi, Spacer(1, 10),
                ]))
        except Exception as _wi_err:
            logger.warning(f"Walk-in section build failed, continuing: {_wi_err}")

        # Top-5 Performers across all branches (by profit)
        # v213.3 (18/05/2026): skipped in lite mode — heavy table + lookups.
        # v213.232 — `_lookup_code_cov` is defined ONCE at this (outer) scope so
        # BOTH the Top-5 and the Slow-Pace sections can use it. It was previously
        # nested inside `if salespeople and not lite:`, so a report with no
        # salespeople (but with slow-pace rows) hit UnboundLocalError and silently
        # dropped the Slow-Pace section.
        code_map_cov = name_to_code or {}
        def _lookup_code_cov(nm: str) -> str:
            if not nm:
                return "-"
            k = nm.strip().upper()
            if k in code_map_cov: return code_map_cov[k]
            f = k.split(" ")[0] if k else ""
            if f and f in code_map_cov: return code_map_cov[f]
            return "-"

        if salespeople and not lite:
            top5 = sorted(salespeople, key=lambda x: -(x.get("total_profit", 0)))[:5]
            if top5:
                elements.append(Paragraph("Top 5 Performers (Overall)", section_style))
                name_cell_cover = ParagraphStyle("EmpNameCellCover", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=11, textColor=colors.HexColor("#111827"))
                # pt.300 — "Bills" column (user request) so leadership sees volume next to value.
                top_data = [["Rank", "Employee", "Code", "Branch", "Gross Profit (AED)", "Sales (AED)", "Bills"]]
                for i, sp in enumerate(top5, 1):
                    nm = sp.get('sales_person', '')
                    top_data.append([
                        f"#{i}",
                        Paragraph(f"{nm}{_cross_branch_note(sp)}", name_cell_cover),
                        _lookup_code_cov(nm),
                        sp.get('branch', ''),
                        Paragraph(_fmt_pdf(sp.get('total_profit', 0)), name_cell_cover),
                        Paragraph(_fmt_pdf(sp.get('total_sales', 0)), name_cell_cover),
                        str(int(sp.get('total_bills') or sp.get('bill_count') or 0)),
                    ])
                # v213.81 — Match dimensions to the Bottom 5 Slow-Pace
                # table below so the two leaderboards read as a single
                # unit (user complaint: "I FIND THE DIFFERENCE OF TOP AND
                # LOW, I WANT MAKE THE TOP PERFORMANCE LIKE THE LOW
                # PERFORMANCE"). Identical first-four columns + same total
                # width = 510pt + same maroon banner = visual parity.
                top_table = Table(
                    top_data,
                    colWidths=[30, 140, 35, 70, 100, 100, 35],
                    repeatRows=1,
                )
                top_table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),  # All header cells centered
                    ("ALIGN", (0, 1), (0, -1), "CENTER"),  # Rank col centered
                    ("ALIGN", (2, 1), (2, -1), "CENTER"),  # Code col centered
                    ("ALIGN", (4, 1), (-1, -1), "RIGHT"),  # Numeric cols right-aligned
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FDF7F9")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]))
                elements.append(top_table)

        # v213.79 — Bottom 5 Slow-Pace Salespeople. Sits directly under
        # the Top 5 Performers table on Page 2 so leadership sees both
        # ends of the curve in one glance. Ranks by GP % (Nishka's
        # primary KPI — sales targets are typically 0 in this dataset).
        if slow_pace_bottom5:
            try:
                elements.append(Spacer(1, 10))
                elements.append(Paragraph(
                    "Bottom 5 by GP Target % (Slow-Pace)",
                    section_style,
                ))
                slow_data = [["Rank", "Employee", "Code", "Branch",
                               _hdr("MTD GP (AED)", 9), _hdr("GP Target (AED)", 9), "GP %", "4-Wk Trend"]]
                _name_cell_slow = ParagraphStyle(
                    "EmpNameCellSlow", parent=styles["Normal"],
                    fontName="Helvetica", fontSize=9, leading=11,
                    textColor=colors.HexColor("#111827"),
                )
                _slow_meta = []  # (row_idx, gp_tier)
                for i, r in enumerate(slow_pace_bottom5, 1):
                    nm = r.get("sales_person", "")
                    g_pct = r.get("gp_pct", 0) or 0
                    g_tier = "red" if g_pct < 70 else ("amber" if g_pct < 95 else "green")
                    # v213.84 — 4-week GP-pace mini-spark for this person.
                    _trend_arr = r.get("gp_pct_4w") or []
                    spark = _gmd_trend_spark(_trend_arr) if _trend_arr else ""
                    slow_data.append([
                        f"#{i}",
                        Paragraph(nm, _name_cell_slow),
                        r.get("code") or _lookup_code_cov(nm),
                        r.get("branch", ""),
                        Paragraph(_fmt_pdf(r.get('mtd_gp', 0)), _name_cell_slow),
                        Paragraph(_fmt_pdf(r.get('gp_target', 0)), _name_cell_slow),
                        f"{g_pct:.1f}%",
                        spark,
                    ])
                    _slow_meta.append((len(slow_data) - 1, g_tier))
                slow_table = Table(
                    slow_data,
                    # v213.84 — Added "4-Wk Trend" column. Total still ≈ 510pt.
                    colWidths=[30, 130, 30, 65, 75, 75, 50, 55],
                    repeatRows=1,
                )
                _slow_style = [
                    # v213.81 — Match the Top 5 banner colour + dimensions so
                    # the two leaderboards read as a uniform pair. Visual
                    # cue for "slow pace" stays in the GP % cell shading.
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    # v213.81 — All header cells horizontally centered.
                    ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                    ("ALIGN", (0, 1), (0, -1), "CENTER"),  # Rank
                    ("ALIGN", (2, 1), (2, -1), "CENTER"),  # Code
                    ("ALIGN", (4, 1), (-1, -1), "RIGHT"),  # Numeric
                    ("ALIGN", (6, 1), (6, -1), "CENTER"),  # GP %
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FDF7F9")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
                _slow_tier_bg = {
                    "green": colors.HexColor("#DCFCE7"),
                    "amber": colors.HexColor("#FEF3C7"),
                    "red":   colors.HexColor("#FEE2E2"),
                }
                _slow_tier_fg = {
                    "green": colors.HexColor("#065F46"),
                    "amber": colors.HexColor("#92400E"),
                    "red":   colors.HexColor("#991B1B"),
                }
                for r_idx, g_t in _slow_meta:
                    _slow_style.append(("BACKGROUND", (6, r_idx), (6, r_idx), _slow_tier_bg.get(g_t, colors.white)))
                    _slow_style.append(("TEXTCOLOR", (6, r_idx), (6, r_idx), _slow_tier_fg.get(g_t, colors.black)))
                slow_table.setStyle(TableStyle(_slow_style))
                elements.append(KeepTogether([slow_table, Spacer(1, 4)]))
            except Exception as _sl_e:
                logger.warning(f"Slow-pace bottom-5 section build failed, continuing: {_sl_e}")
        # Push the rest of the content (KPI Summary, branch tables, etc.) onto the next page
        elements.append(PageBreak())
    except Exception as _hx:
        logger.warning(f"PDF cover page build failed, continuing: {_hx}")
    # ============ END HIGHLIGHTS COVER PAGE ============

    # KPI Summary Table
    elements.append(Paragraph("KPI Summary", section_style))
    kpi_data = [
        ["Metric", "Value"],
        ["Turnover (Net) (AED)", _dh_cell(kpi.get('turnover_net', 0))],
        ["Avg Turnover/Day (AED)", _dh_cell(kpi.get('avg_turnover', 0))],
        ["Gold Gross Weight", f"{kpi.get('total_gold_weight', 0):,.3f} gm"],
        ["Avg Gold Weight/Day", f"{kpi.get('avg_weight', 0):,.3f} gm"],
    ] + ([["Silver Weight (Ag)", f"{kpi.get('silver_weight', 0):,.3f} gm"]] if kpi.get('silver_weight') else []) + [
        ["Studded Value (AED)", _dh_cell(kpi.get('diamond_silver_value', 0))],
        ["Avg Studded/Day (AED)", _dh_cell(kpi.get('avg_studded', 0))],
        ["Gross Profit (AED)", _dh_cell(kpi.get('gross_profit', 0))],
        # v209 (15/05/2026): Profit Margin must use the same denominator
        # as the cover-page tile (= turnover_net, post-discount) so the
        # report doesn't show "9.5% in summary" vs "9.9% in header" for the
        # same numbers.
        ["GP", f"{((kpi.get('gross_profit',0) / kpi.get('turnover_net',1)) * 100):.1f}%" if kpi.get('turnover_net') else "0.0%"],
        ["Total Bills", f"{kpi.get('total_bills', 0):,}"],
        ["Avg Bills/Day", f"{kpi.get('avg_bills', 0):.1f}"],
        ["Data Days", f"{kpi.get('num_data_days', 0)}"],
    ]
    t = Table(kpi_data, colWidths=[140, 160], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9FB")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 10))

    # pt.31 — Promotion Expense (Zero-Making): GP the company absorbed on
    # below-cost / zero-making promotional offers, with the GROSS WEIGHT of
    # gold given away, so leadership sees the printed figure (not just mobile).
    if promo_expense and (promo_expense.get("gp_absorbed", 0) or promo_expense.get("gross_wt", 0)):
        elements.append(Paragraph("Promotion Expense (Zero-Making)", section_style))
        _thr = promo_expense.get("threshold_pct", 90)
        pe_kpi = [
            ["Metric", "Value"],
            ["GP Absorbed (AED)", _dh_cell(promo_expense.get("gp_absorbed", 0))],
            ["Gross Wt", f"{promo_expense.get('gross_wt', 0):,.3f} gm"],
            ["Confirmed exempt (pieces)", f"{promo_expense.get('confirmed_lines', 0):,}"],
            [f"Detected \u2265{_thr}% making disc. (pieces)", f"{promo_expense.get('detected_count', 0):,}"],
        ]
        pe_t = Table(pe_kpi, colWidths=[190, 110], repeatRows=1)
        pe_t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#8B1A3A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFF0F5")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(pe_t)
        _pe_branches = promo_expense.get("by_branch") or []
        if _pe_branches:
            elements.append(Spacer(1, 6))
            _PROMO_GP_FLAG = 10.0  # ≥10% of a branch's GP given away on making = outsized
            pe_bw = [["Branch", "Items", "Gross Wt (gm)", "% of GP", "GP Absorbed (AED)"]]
            _flag_rows = []
            for _ri, b in enumerate(_pe_branches, start=1):
                _pct = b.get("promo_pct_of_gp")
                if _pct is None:
                    _pct_txt = "n/a"
                    _flagged = True  # negative / zero GP branch — worth flagging
                else:
                    _pct_txt = f"{_pct:.1f}%"
                    _flagged = _pct >= _PROMO_GP_FLAG
                if _flagged:
                    _flag_rows.append(_ri)
                    _pct_txt = "! " + _pct_txt
                pe_bw.append([
                    b.get("branch", ""),
                    f"{b.get('items', 0):,}",
                    f"{b.get('gross_wt', 0):,.3f}",
                    _pct_txt,
                    _dh_cell(b.get("promotion_expense", 0), size=8),
                ])
            pe_bt = Table(pe_bw, colWidths=[130, 55, 90, 65, 100], repeatRows=1)
            _pe_style = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#B45309")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFF7ED")]),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
            for _fr in _flag_rows:
                # red + bold on the "% of GP" cell (col 3) of flagged branches
                _pe_style.append(("TEXTCOLOR", (3, _fr), (3, _fr), colors.HexColor("#DC2626")))
                _pe_style.append(("FONTNAME", (3, _fr), (3, _fr), "Helvetica-Bold"))
            pe_bt.setStyle(TableStyle(_pe_style))
            elements.append(pe_bt)
            if _flag_rows:
                _flag_note = ParagraphStyle("PromoFlagNote", parent=styles["Normal"], fontSize=7, textColor=colors.HexColor("#DC2626"), spaceBefore=3)
                elements.append(Paragraph(
                    f"! = branch giving away \u2265{_PROMO_GP_FLAG:.0f}% of its store GP on making (or operating at a loss). % of GP = promo cost \u00f7 that branch's true store GP.",
                    _flag_note,
                ))
        elements.append(Spacer(1, 10))

    # v238 (06/2026): Branch-wise Performance now renders right after the
    # 6-Month Turnover Trend (moved up per user request) — see the block just
    # before the Gold Making Discount section above.

    # Gold Purity Sales Breakdown (Turnover by Karat)
    gpb = kpi.get("gold_purity_breakdown", {})
    if gpb:
        elements.append(Paragraph("Gold Jewellery - Purity Breakdown", section_style))
        total_gold_sales = sum(v.get("net_amount", 0) for k, v in gpb.items() if k != "OTHER")
        total_gold_wt = sum(v.get("gross_wt", 0) for k, v in gpb.items() if k != "OTHER")
        gold_sale_data = [["Purity", "Net Amount (AED)", "Weight (gm)", "Bills", "% of Gold"]]
        for purity, v in sorted(gpb.items(), key=lambda x: -(x[1].get("net_amount", 0))):
            if purity == "OTHER":
                continue
            pct = (v.get("net_amount", 0) / total_gold_sales * 100) if total_gold_sales > 0 else 0
            gold_sale_data.append([
                purity,
                _dh_cell(v.get('net_amount', 0)),
                f"{v.get('gross_wt', 0):,.3f}",
                str(v.get("bills", 0)),
                f"{pct:.1f}%",
            ])
        gold_sale_data.append([
            "Total", _dh_cell(total_gold_sales, bold=True), f"{total_gold_wt:,.3f}", "", "100%"
        ])
        t_gs = Table(gold_sale_data, colWidths=[60, 110, 90, 50, 70], repeatRows=1)
        t_gs.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D4A017")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#FFFBEB")]),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FEF3C7")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t_gs)
        elements.append(Spacer(1, 10))

        # v211 (15/05/2026): Per-branch Gold Purity table — render below
        # the consolidated total so the user sees each branch's contribution
        # immediately after the rollup. Skipped for single-branch reports
        # since the consolidated total is already that branch's number.
        _is_single_branch_gp = len((period_info.get("branches_selected") or [])) == 1
        if branch_gold_purity and not _is_single_branch_gp:
            _bgp_block = [Paragraph("Branch-wise Gold Purity Breakdown", section_style)]
            for branch_name in sorted(branch_gold_purity.keys()):
                purities = branch_gold_purity[branch_name]
                total_br_gold = sum(v.get("net_amount", 0) for v in purities.values() if isinstance(v, dict))
                branch_heading = Paragraph(f"<b>{branch_name}</b>", ParagraphStyle("BranchNameTop", parent=styles["Normal"], fontSize=10, spaceBefore=6, spaceAfter=2, textColor=colors.HexColor("#8B1A3A")))
                br_gold_data = [["Purity", _hdr("Net Amt (AED)", 8, 2), "Wt (gm)", "Bills", "%", _hdr("Making GP (AED)", 8, 2), _hdr("Stone GP (AED)", 8, 2), _hdr("Total GP (AED)", 8, 2), _hdr("Gold GP %", 8, 2)]]
                for purity, v in sorted(purities.items(), key=lambda x: -(x[1].get("net_amount", 0) if isinstance(x[1], dict) else 0)):
                    if purity == "OTHER" or not isinstance(v, dict):
                        continue
                    pct = (v.get("net_amount", 0) / total_br_gold * 100) if total_br_gold > 0 else 0
                    _btp = v.get("total_profit")
                    if _btp is None:
                        _btp = (v.get("making_profit", 0) or 0) + (v.get("stone_profit", 0) or 0)
                    br_gold_data.append([
                        purity, _dh_cell(v.get('net_amount', 0), size=7), f"{v.get('gross_wt', 0):,.3f}",
                        str(v.get("bills", 0)), f"{pct:.1f}%",
                        _dh_cell(v.get('making_profit', 0), size=7), _dh_cell(v.get('stone_profit', 0), size=7), _dh_cell(_btp, size=7),
                        _gold_gp_pct(v, purity, size=7),
                    ])
                if len(br_gold_data) > 1:
                    t_bgp_top = Table(br_gold_data, colWidths=[34, 62, 46, 26, 30, 58, 54, 58, 44], repeatRows=1)
                    t_bgp_top.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D4A017")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFFBEB")]),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]))
                    _bgp_block.append(KeepTogether([branch_heading, t_bgp_top, Spacer(1, 4)]))
            if len(_bgp_block) > 1:
                elements.extend(_landscape(_bgp_block, _LANDSCAPE_W))  # pt.431 — 9 columns → own landscape page(s)

    # Studded Jewellery - Category Sales Breakdown
    ab = kpi.get("article_breakdown", [])
    studded_articles = [a for a in ab if not a.get("is_gold", False)] if ab else []
    if not studded_articles:
        # Fallback: use studded_breakdown from kpi
        sb = kpi.get("studded_breakdown", {})
        if sb:
            studded_articles = [{"label": k, "sales_amount": v, "gross_wt": 0, "bills": 0, "is_gold": False} for k, v in sb.items()]
    if studded_articles:
        elements.append(Paragraph("Studded Jewellery - Category Breakdown", section_style))
        total_studded_sales = sum(a.get("sales_amount", 0) for a in studded_articles)
        studded_sale_data = [["Category", "Net Amount (AED)", "Weight (gm)", "Bills", "% of Studded"]]
        for a in sorted(studded_articles, key=lambda x: -(x.get("sales_amount", 0))):
            pct = (a.get("sales_amount", 0) / total_studded_sales * 100) if total_studded_sales > 0 else 0
            studded_sale_data.append([
                a.get("label", a.get("article_type", "")),
                _dh_cell(a.get('sales_amount', 0)),
                f"{a.get('gross_wt', 0):,.3f}",
                str(a.get("bills", 0)),
                f"{pct:.1f}%",
            ])
        studded_sale_data.append([
            "Total", _dh_cell(total_studded_sales, bold=True), "", "", "100%"
        ])
        t_ss = Table(studded_sale_data, colWidths=[100, 100, 80, 50, 70], repeatRows=1)
        t_ss.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F5F3FF")]),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#EDE9FE")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t_ss)
        elements.append(Spacer(1, 10))

        # v211 (15/05/2026): Per-branch Studded table — render below
        # the consolidated total so each branch's studded mix appears
        # right after the rollup. Skipped for single-branch reports.
        _is_single_branch_st = len((period_info.get("branches_selected") or [])) == 1
        if branch_studded_articles and not _is_single_branch_st:
            elements.append(Paragraph("Branch-wise Studded Breakdown", section_style))
            for branch_name in sorted(branch_studded_articles.keys()):
                articles = branch_studded_articles[branch_name]
                total_br_stud = sum(v.get("net_amount", 0) for v in articles.values() if isinstance(v, dict))
                branch_heading_s = Paragraph(f"<b>{branch_name}</b>", ParagraphStyle("BranchNameSTop", parent=styles["Normal"], fontSize=10, spaceBefore=6, spaceAfter=2, textColor=colors.HexColor("#7C3AED")))
                br_stud_data = [["Category", "Net Amount (AED)", "Weight (gm)", "Bills", "%"]]
                for art, v in sorted(articles.items(), key=lambda x: -(x[1].get("net_amount", 0) if isinstance(x[1], dict) else 0)):
                    if not isinstance(v, dict):
                        continue
                    pct = (v.get("net_amount", 0) / total_br_stud * 100) if total_br_stud > 0 else 0
                    br_stud_data.append([art, _dh_cell(v.get('net_amount', 0), size=8), f"{v.get('gross_wt', 0):,.3f}", str(v.get("bills", 0)), f"{pct:.1f}%"])
                if len(br_stud_data) > 1:
                    t_bsa_top = Table(br_stud_data, colWidths=[90, 100, 70, 40, 50], repeatRows=1)
                    t_bsa_top.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                        ("ALIGN", (0, 0), (0, -1), "LEFT"),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F3FF")]),
                        ("TOPPADDING", (0, 0), (-1, -1), 3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ]))
                    elements.append(KeepTogether([branch_heading_s, t_bsa_top, Spacer(1, 4)]))
            elements.append(Spacer(1, 8))

    # Gold Profit Breakdown
    elements.append(Paragraph("Profit Breakdown", section_style))
    profit_data = [
        ["Category", "Amount (AED)", "% of Total"],
        ["Gold Gross Profit", _dh_cell(kpi.get('gold_gross_profit', kpi.get('gold_making_profit', 0))), f"{((kpi.get('gold_gross_profit', kpi.get('gold_making_profit', 0)) / max(kpi.get('gross_profit', 1), 1)) * 100):.1f}%"],
        ["  Making Profit", _dh_cell(kpi.get('gold_making_profit', 0)), ""],
        ["  Stone Profit", _dh_cell(kpi.get('gold_stone_profit', 0)), ""],
        ["Studded Profit", _dh_cell(kpi.get('diamond_profit', 0)), f"{((kpi.get('diamond_profit', 0) / max(kpi.get('gross_profit', 1), 1)) * 100):.1f}%"],
    ]
    # Add studded sub-items
    spb = kpi.get("studded_profit_breakdown", {})
    for name, val in sorted(spb.items(), key=lambda x: -(x[1].get("profit", 0) if isinstance(x[1], dict) else x[1])):
        profit_val = val.get("profit", 0) if isinstance(val, dict) else val
        profit_data.append([f"  {name}", _dh_cell(profit_val), ""])
    # pt.252 — silver GP on its own line (Profit column = net − total cost, like diamond)
    if kpi.get('silver_profit') or kpi.get('silver_turnover'):
        profit_data.append(["Silver Profit", _dh_cell(kpi.get('silver_profit', 0)), f"{((kpi.get('silver_profit', 0) / max(kpi.get('gross_profit', 1), 1)) * 100):.1f}%"])

    t2 = Table(profit_data, colWidths=[160, 120, 80])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1565C0")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F7FF")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t2)
    elements.append(Spacer(1, 10))

    # Gold Purity Table
    gpb = kpi.get("gold_purity_breakdown", {})
    if gpb:
        elements.append(Paragraph("Gold Profit by Karat", section_style))
        gold_table_data = [["Purity", "Making GP", "Stone GP", "Total GP", "Making %", "Gold GP %", "Discount", "Discount %"]]
        for purity, v in sorted(gpb.items(), key=lambda x: -(x[1].get("net_amount", 0))):
            if purity == "OTHER":
                continue
            _tp = v.get('total_profit')
            if _tp is None:
                _tp = (v.get('making_profit', 0) or 0) + (v.get('stone_profit', 0) or 0)
            gold_table_data.append([
                purity,
                _dh_cell(v.get('making_profit', 0)),
                _dh_cell(v.get('stone_profit', 0)),
                _dh_cell(_tp),
                f"{v.get('making_profit_pct', 0):.1f}%",
                _gold_gp_pct(v, purity, size=8),
                _dh_cell(v.get('discount', 0)),
                f"{v.get('discount_pct', 0):.1f}%",
            ])
        t3 = Table(gold_table_data, colWidths=[42, 70, 64, 70, 50, 54, 70, 50], repeatRows=1)
        t3.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D4A017")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFFBEB")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t3)
        elements.append(Paragraph(_gold_gp_tier_legend(), ParagraphStyle(
            "GoldGpLegend", parent=styles["Normal"], fontSize=6.5, leading=8, textColor=colors.HexColor("#6B7280"))))
        elements.append(Spacer(1, 10))

    # pt.304 — Karat Trend: Gold GP % + Net sales per karat, last 6 months (store-scoped).
    if isinstance(karat_trend, dict) and karat_trend.get("karats") and karat_trend.get("months"):
        elements.extend(_karat_trend_section(karat_trend, section_style, styles))
        elements.append(Spacer(1, 10))

    # Studded Article Breakdown — v210 (15/05/2026) restructured columns
    # to user-requested layout: Article | Profit | Profit % | Discount |
    # Discount %. The old layout had a confusing "Disc %" column that
    # rendered values like "MC 3231.9%" (collected_making was tiny so the
    # ratio exploded) and a duplicated "Net Disc %" — both removed.
    spb_data = kpi.get("studded_profit_breakdown", {})
    if spb_data and any(isinstance(v, dict) for v in spb_data.values()):
        elements.append(Paragraph("Studded Article Breakdown", section_style))
        article_table_data = [["Article", "GP", "GP%", "Discount", "Discount %"]]
        for article, v in sorted(spb_data.items(), key=lambda x: -(x[1].get("profit", 0) if isinstance(x[1], dict) else x[1])):
            if isinstance(v, dict):
                # Profit % = profit / net (Margin on net). If net unavailable
                # fall back to charge so we don't divide by zero.
                _net = v.get("net_amount") or v.get("charge") or 0
                _profit_pct = (v.get("profit", 0) / _net * 100) if _net else 0
                article_table_data.append([
                    article,
                    _dh_cell(v.get('profit', 0)),
                    f"{_profit_pct:.1f}%",
                    _dh_cell(v.get('discount', 0)),
                    f"{v.get('net_discount_pct', 0):.1f}%",
                ])
        t_art = Table(article_table_data, colWidths=[100, 80, 60, 80, 60], repeatRows=1)
        t_art.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7C3AED")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("ALIGN", (0, 0), (0, -1), "LEFT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F3FF")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t_art)
        elements.append(Spacer(1, 10))

    # Studded Purity Table
    spurity = kpi.get("studded_purity_breakdown", {})
    if spurity:
        elements.append(Paragraph("Studded Profit by Karat", section_style))
        studded_table_data = [["Purity", "GP", "Discount", "Discount %"]]
        for purity, v in sorted(spurity.items(), key=lambda x: -(x[1].get("profit", 0))):
            if purity == "OTHER":
                continue
            studded_table_data.append([
                purity,
                _dh_cell(v.get('profit', 0)),
                _dh_cell(v.get('discount', 0)),
                f"{v.get('discount_pct', 0):.1f}%",
            ])
        t4 = Table(studded_table_data, colWidths=[60, 120, 120, 80], repeatRows=1)
        t4.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#90CAF9")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1A1A2E")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F7FF")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t4)

    # Branch Breakdown — Employee Rankings only
    # (Branch-wise Performance summary moved up to follow the KPI Summary —
    # see v211 (15/05/2026) restructure: "after every total summary we have
    # branches also". Employee Rankings stays at the end as a leaderboard.)
    if branches:
        # All Employees per branch (ranked by profit)
        # v213.3 (18/05/2026): the heaviest section — iterates N branches
        # and renders a full ranking table per branch. Skipping it in lite
        # mode is the single biggest contributor to the speedup that
        # unblocks the user's 8-minute hang on Render free-tier.
        if salespeople and not lite:
            elements.append(Spacer(1, 8))
            elements.append(Paragraph("Employee Rankings by Gross Profit", section_style))
            name_cell_style = ParagraphStyle(
                "EmpNameCell",
                parent=styles["Normal"],
                fontName="Helvetica",
                fontSize=8,
                leading=10,
                textColor=colors.HexColor("#111827"),
            )
            code_map = name_to_code or {}
            def _lookup_code(sp_name: str) -> str:
                if not sp_name:
                    return "-"
                key = sp_name.strip().upper()
                if key in code_map:
                    return code_map[key]
                # Fallback: try first token (first name)
                first = key.split(" ")[0] if key else ""
                if first and first in code_map:
                    return code_map[first]
                return "-"
            for b in branches:
                branch_name = b.get("branch", "")
                branch_sp = sorted([sp for sp in salespeople if sp.get("branch") == branch_name], key=lambda x: -(x.get("total_profit", 0)))
                if not branch_sp:
                    continue
                sp_data = [[f"{branch_name}", "Code", "Gross Profit", "Sales", "Weight", "Bills"]]
                _sp_wt_style = ParagraphStyle("SpWt", parent=styles["Normal"], fontSize=8, leading=9, alignment=2)
                for idx, sp in enumerate(branch_sp, 1):
                    sp_name = sp.get('sales_person', '')
                    name_text = f"#{idx} {sp_name}"
                    # v213.232 — cross-branch (transfer) note: rendered ONLY when
                    # this seller rang bills at a branch other than their home
                    # branch during this period. A clean month shows nothing.
                    _xb = sp.get("cross_branch") or []
                    if _xb:
                        _xb_txt = ", ".join(
                            f"{c['bills']} @ {c['branch']} (AED {c['amount']:,.0f})" for c in _xb
                        )
                        name_para = Paragraph(
                            f"{name_text}<br/><font size=6 color='#B45309'>also rang: {_xb_txt}</font>",
                            name_cell_style,
                        )
                    else:
                        name_para = Paragraph(name_text, name_cell_style)
                    sp_data.append([
                        name_para,
                        _lookup_code(sp_name),
                        _dh_cell(sp.get('total_profit', 0), size=8),
                        _dh_cell(sp.get('total_sales', 0), size=8),
                        _metal_wt_cell(sp.get("total_gross_wt", 0), sp.get("silver_wt", 0), _sp_wt_style, unit=""),
                        str(sp.get("total_bills", 0)),
                    ])
                t6 = Table(sp_data, colWidths=[160, 40, 80, 85, 50, 30], repeatRows=1)
                t6.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6B7280")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                    ("ALIGN", (0, 0), (0, -1), "LEFT"),
                    ("ALIGN", (1, 0), (1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFF9F0")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                # v213.78 — Drop the per-branch KeepTogether: when Musaffah
                # has 10+ salespeople the table grows past a page worth of
                # height, KeepTogether pushes it onto a fresh page leaving
                # the previous one mostly empty (user-reported blank page 8).
                # repeatRows=1 already keeps the header visible on continuation
                # pages, which is the only thing we actually need.
                elements.append(t6)
                elements.append(Spacer(1, 4))
    elements.append(Spacer(1, 16))

    # v213.74 — Salespeople — DTD / MTD / YTD Achievement
    # Mirrors the per-branch DTD/MTD/YTD table introduced in v213.73 but
    # at the salesperson granularity. Top 25 by YTD GP. Only rendered on
    # partial-range exports (when DTD is meaningful) and when not lite.
    if (not lite) and salesperson_periodicity:
        elements.append(Paragraph(
            "Salespeople — DTD / MTD / YTD Achievement",
            section_style,
        ))
        sp_name_style = ParagraphStyle(
            "SpName", parent=styles["Normal"], fontName="Helvetica-Bold",
            fontSize=8, leading=10, textColor=colors.HexColor("#1F2937"),
        )
        sp_data: list = [[
            "Salesperson", "Branch", "Period",
            "Sales", "Gross Profit", "GP %",
        ]]
        # v213.78 — Helper to format target achievement % with tier colour.
        def _ach_pct(actual: float, target: float) -> tuple[str, str]:
            if not target or target <= 0:
                return ("—", "amber")
            pct = (actual / target) * 100.0
            if pct >= 100:
                tier = "green"
            elif pct >= 70:
                tier = "amber"
            else:
                tier = "red"
            return (f"{pct:.1f}%", tier)

        # Track tier metadata for cell-level background colours
        # v213.81 — Drop the Sales % column. Nishka uploads only GP
        # targets (target_amount is always 0), so Sales % was rendering
        # "—" on every row — pure visual noise. GP % is the real KPI.
        sp_pct_meta: list = []  # (row_idx, gp_col_tier)
        for idx_sp, sp in enumerate(salesperson_periodicity):
            sp_name = (sp.get("sales_person") or "").title()
            sp_branch = (sp.get("branch") or "").title()
            dtd = sp.get("dtd") or {}
            mtd = sp.get("mtd") or {}
            ytd = sp.get("ytd") or {}
            # DTD achievement % uses MTD-target prorated by days elapsed.
            try:
                from calendar import monthrange as _mr
                _dt_ = (period_info.get("date_to") or "")
                if len(_dt_) >= 10:
                    _y_ = int(_dt_[0:4]); _m_ = int(_dt_[5:7]); _elapsed = int(_dt_[8:10])
                    _days_in_month = _mr(_y_, _m_)[1]
                else:
                    _days_in_month = 30; _elapsed = 0
                _pace = (_elapsed / _days_in_month) if _days_in_month else 0
            except Exception:
                _pace = 0
            _dtd_gp_t    = (mtd.get("gp_target") or 0) * _pace
            dtd_g_pct, dtd_g_tier = _ach_pct(dtd.get("gp", 0), _dtd_gp_t)
            mtd_g_pct, mtd_g_tier = _ach_pct(mtd.get("gp", 0), mtd.get("gp_target") or 0)
            ytd_g_pct, ytd_g_tier = _ach_pct(ytd.get("gp", 0), ytd.get("gp_target") or 0)

            row_dtd = [
                Paragraph(sp_name, sp_name_style),
                Paragraph(sp_branch, sp_name_style),
                "DTD",
                _dh_cell(dtd.get("sales", 0), size=8),
                _dh_cell(dtd.get("gp", 0), size=8),
                dtd_g_pct,
            ]
            sp_data.append(row_dtd)
            sp_pct_meta.append((len(sp_data) - 1, dtd_g_tier))

            # v213.81 — Bring back the 3-row SPAN per salesperson so the
            # name + branch only show on the DTD row. ReportLab CAN split
            # a Table at row boundaries that are NOT inside a SPAN, so as
            # long as each individual SPAN block is small enough to fit
            # in remaining page space (3 short rows = ~30pt), the table
            # naturally pages without blank pages. User complaint: "ITS
            # NOT NICE MULTIPLE TIMES NAME REPEATED".
            row_mtd = ["", "",
                        "MTD",
                        _dh_cell(mtd.get("sales", 0), size=8),
                        _dh_cell(mtd.get("gp", 0), size=8),
                        mtd_g_pct]
            sp_data.append(row_mtd)
            sp_pct_meta.append((len(sp_data) - 1, mtd_g_tier))

            row_ytd = ["", "",
                        "YTD",
                        _dh_cell(ytd.get("sales", 0), size=8),
                        _dh_cell(ytd.get("gp", 0), size=8),
                        ytd_g_pct]
            sp_data.append(row_ytd)
            sp_pct_meta.append((len(sp_data) - 1, ytd_g_tier))

        if len(sp_data) > 1:  # has at least one salesperson row
            # v213.81 — 6 columns now (Sales % dropped). Total width 510pt.
            t_sp = Table(
                sp_data,
                colWidths=[110, 70, 40, 110, 110, 70],
                repeatRows=1,
            )
            _tier_bg_sp = {
                "green": colors.HexColor("#DCFCE7"),
                "amber": colors.HexColor("#FEF3C7"),
                "red":   colors.HexColor("#FEE2E2"),
            }
            _tier_fg_sp = {
                "green": colors.HexColor("#065F46"),
                "amber": colors.HexColor("#92400E"),
                "red":   colors.HexColor("#991B1B"),
            }
            style_cmds = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                # v213.81 — All header cells horizontally centered.
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("ALIGN", (3, 1), (4, -1), "RIGHT"),   # Sales + GP numeric
                ("ALIGN", (5, 1), (5, -1), "CENTER"),  # GP %
                ("ALIGN", (0, 1), (1, -1), "LEFT"),
                ("ALIGN", (2, 1), (2, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
            # Zebra-stripe per salesperson (each block is 3 consecutive rows)
            # + SPAN name/branch across the 3-row group so the name renders
            # exactly ONCE per salesperson (v213.81 — user complaint about
            # repeated names). SPANs prevent ReportLab from splitting INSIDE
            # a group, but it can still split BETWEEN groups so the table
            # paginates naturally with repeatRows=1.
            for idx_sp in range(len(salesperson_periodicity)):
                start_row = 1 + idx_sp * 3
                end_row = start_row + 2
                bg = colors.HexColor("#FFFFFF") if idx_sp % 2 == 0 else colors.HexColor("#F9FAFB")
                style_cmds.append(("BACKGROUND", (0, start_row), (-1, end_row), bg))
                # SPAN the Salesperson name and Branch columns across the
                # 3 rows of this group.
                style_cmds.append(("SPAN", (0, start_row), (0, end_row)))
                style_cmds.append(("SPAN", (1, start_row), (1, end_row)))
                # Bottom border on the last row of the group
                style_cmds.append(("LINEBELOW", (0, end_row), (-1, end_row), 0.8, colors.HexColor("#94A3B8")))
            # Apply tier background to the GP % cell (col 5).
            for r_idx, g_tier in sp_pct_meta:
                style_cmds.append(("BACKGROUND", (5, r_idx), (5, r_idx), _tier_bg_sp.get(g_tier, colors.white)))
                style_cmds.append(("TEXTCOLOR", (5, r_idx), (5, r_idx), _tier_fg_sp.get(g_tier, colors.black)))
            t_sp.setStyle(TableStyle(style_cmds))
            elements.append(t_sp)
            elements.append(Spacer(1, 12))

    # v213.75 — Categories — DTD / MTD / YTD Achievement
    # Single-row-per-period table (one block per article-type) so directors
    # can spot "where did the DTD slip — Gold Jewellery, Diamond, Coins?"
    # without needing a second export.
    # v213.81 — Added per-category Achievement % (Sales % and GP %).
    # We don't store per-category targets, so each category's target is
    # synthesised as the YTD-share of the company-wide monthly target.
    # User explicitly asked NOT to render the target amount, only the %.
    if (not lite) and category_periodicity:
        elements.append(Paragraph(
            "Categories — DTD / MTD / YTD Achievement",
            section_style,
        ))
        cat_name_style = ParagraphStyle(
            "CatName", parent=styles["Normal"], fontName="Helvetica-Bold",
            fontSize=8, leading=10, textColor=colors.HexColor("#1F2937"),
        )
        # Compute YTD share per category so we can synthesise target.
        _total_ytd_sales = sum((c.get("ytd") or {}).get("sales", 0) for c in category_periodicity) or 1.0
        _total_ytd_gp    = sum((c.get("ytd") or {}).get("gp", 0)    for c in category_periodicity) or 1.0
        # Pull company-wide month targets from targets_data totals.
        # Structure: targets_data.totals.{mtd|ytd}.{sales|gp}.{actual,target,achievement_pct,tier}
        _tot = (targets_data or {}).get("totals") or {}
        _mtd_tot = _tot.get("mtd") or {}
        _ytd_tot = _tot.get("ytd") or {}
        _company_sales_target_mtd = float(((_mtd_tot.get("sales") or {}).get("target")) or 0)
        _company_gp_target_mtd    = float(((_mtd_tot.get("gp") or {}).get("target")) or 0)
        _company_sales_target_ytd_total = float(((_ytd_tot.get("sales") or {}).get("target")) or 0)
        _company_gp_target_ytd_total    = float(((_ytd_tot.get("gp") or {}).get("target")) or 0)
        # Days-elapsed pace factor (for DTD)
        try:
            from calendar import monthrange as _mr2
            _dt_2 = (period_info.get("date_to") or "")
            if len(_dt_2) >= 10:
                _y2 = int(_dt_2[0:4]); _m2 = int(_dt_2[5:7]); _e2 = int(_dt_2[8:10])
                _days2 = _mr2(_y2, _m2)[1]
            else:
                _days2 = 30; _e2 = 0
            _pace2 = (_e2 / _days2) if _days2 else 0
        except Exception:
            _pace2 = 0

        def _cat_pct_cell(actual: float, target: float) -> tuple[str, str]:
            if not target or target <= 0:
                return ("—", "amber")
            pct = (actual / target) * 100.0
            if pct >= 100:
                return (f"{pct:.1f}%", "green")
            if pct >= 70:
                return (f"{pct:.1f}%", "amber")
            return (f"{pct:.1f}%", "red")

        cat_data: list = [[
            "Category", "Period", "Sales", "Sales %", "Gross Profit", "GP %",
        ]]
        cat_row_meta: list = []
        cat_pct_meta: list = []  # (row_idx, sales_tier, gp_tier)
        for cat in category_periodicity:
            label = cat.get("label") or cat.get("category") or "—"
            ytd_s = (cat.get("ytd") or {}).get("sales", 0)
            ytd_g = (cat.get("ytd") or {}).get("gp", 0)
            share_s = (ytd_s / _total_ytd_sales) if _total_ytd_sales else 0
            share_g = (ytd_g / _total_ytd_gp)    if _total_ytd_gp    else 0
            # v213.84 — Prefer prior-year same-period share for the YTD
            # achievement % weighting. Using current YTD share is
            # mathematically degenerate (collapses to a constant
            # company-wide % for every category, which the user spotted
            # in the PDF). Prior-year share is an INDEPENDENT baseline
            # that produces honest per-category numbers.
            py_share_s = cat.get("prior_year_sales_share")
            py_share_g = cat.get("prior_year_gp_share")
            ytd_share_s = py_share_s if py_share_s is not None else share_s
            ytd_share_g = py_share_g if py_share_g is not None else share_g
            cat_sales_t_mtd = _company_sales_target_mtd * share_s
            cat_gp_t_mtd    = _company_gp_target_mtd    * share_g
            cat_sales_t_dtd = cat_sales_t_mtd * _pace2
            cat_gp_t_dtd    = cat_gp_t_mtd    * _pace2
            # YTD target uses the actual company-wide YTD total target
            # weighted by the prior-year category share (independent
            # baseline — no longer degenerate).
            cat_sales_t_ytd = _company_sales_target_ytd_total * ytd_share_s
            cat_gp_t_ytd    = _company_gp_target_ytd_total    * ytd_share_g

            dtd_s = (cat.get("dtd") or {}).get("sales", 0)
            dtd_g = (cat.get("dtd") or {}).get("gp", 0)
            mtd_s = (cat.get("mtd") or {}).get("sales", 0)
            mtd_g = (cat.get("mtd") or {}).get("gp", 0)

            dtd_sp, dtd_st = _cat_pct_cell(dtd_s, cat_sales_t_dtd)
            dtd_gp, dtd_gt = _cat_pct_cell(dtd_g, cat_gp_t_dtd)
            mtd_sp, mtd_st = _cat_pct_cell(mtd_s, cat_sales_t_mtd)
            mtd_gp_, mtd_gt = _cat_pct_cell(mtd_g, cat_gp_t_mtd)
            ytd_sp, ytd_st = _cat_pct_cell(ytd_s, cat_sales_t_ytd)
            ytd_gp_, ytd_gt = _cat_pct_cell(ytd_g, cat_gp_t_ytd)

            start_idx = len(cat_data)
            cat_data.append([
                Paragraph(label, cat_name_style), "DTD",
                _dh_cell(dtd_s, size=8), dtd_sp,
                _dh_cell(dtd_g, size=8), dtd_gp,
            ])
            cat_pct_meta.append((len(cat_data) - 1, dtd_st, dtd_gt))
            cat_data.append([
                "", "MTD",
                _dh_cell(mtd_s, size=8), mtd_sp,
                _dh_cell(mtd_g, size=8), mtd_gp_,
            ])
            cat_pct_meta.append((len(cat_data) - 1, mtd_st, mtd_gt))
            cat_data.append([
                "", "YTD",
                _dh_cell(ytd_s, size=8), ytd_sp,
                _dh_cell(ytd_g, size=8), ytd_gp_,
            ])
            cat_pct_meta.append((len(cat_data) - 1, ytd_st, ytd_gt))
            cat_row_meta.append((start_idx, len(cat_data) - 1))

        if len(cat_data) > 1:
            t_cat = Table(cat_data, colWidths=[130, 50, 100, 50, 130, 50], repeatRows=1)
            cat_style_cmds = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                # v213.81 — All header cells centered
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("ALIGN", (2, 1), (2, -1), "RIGHT"),
                ("ALIGN", (4, 1), (4, -1), "RIGHT"),
                ("ALIGN", (3, 1), (3, -1), "CENTER"),
                ("ALIGN", (5, 1), (5, -1), "CENTER"),
                ("ALIGN", (0, 0), (0, -1), "LEFT"),
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
            _cat_tier_bg = {
                "green": colors.HexColor("#DCFCE7"),
                "amber": colors.HexColor("#FEF3C7"),
                "red":   colors.HexColor("#FEE2E2"),
            }
            _cat_tier_fg = {
                "green": colors.HexColor("#065F46"),
                "amber": colors.HexColor("#92400E"),
                "red":   colors.HexColor("#991B1B"),
            }
            for idx, (s_row, e_row) in enumerate(cat_row_meta):
                bg = colors.HexColor("#FFFFFF") if idx % 2 == 0 else colors.HexColor("#F9FAFB")
                cat_style_cmds.append(("BACKGROUND", (0, s_row), (-1, e_row), bg))
                cat_style_cmds.append(("SPAN", (0, s_row), (0, e_row)))
                cat_style_cmds.append(("LINEBELOW", (0, e_row), (-1, e_row), 0.8, colors.HexColor("#94A3B8")))
            for r_idx, s_tier, g_tier in cat_pct_meta:
                cat_style_cmds.append(("BACKGROUND", (3, r_idx), (3, r_idx), _cat_tier_bg.get(s_tier, colors.white)))
                cat_style_cmds.append(("TEXTCOLOR", (3, r_idx), (3, r_idx), _cat_tier_fg.get(s_tier, colors.black)))
                cat_style_cmds.append(("BACKGROUND", (5, r_idx), (5, r_idx), _cat_tier_bg.get(g_tier, colors.white)))
                cat_style_cmds.append(("TEXTCOLOR", (5, r_idx), (5, r_idx), _cat_tier_fg.get(g_tier, colors.black)))
            t_cat.setStyle(TableStyle(cat_style_cmds))
            elements.append(t_cat)
            elements.append(Spacer(1, 12))

    # v211 (15/05/2026): Branch-wise Gold Purity and Studded Breakdowns
    # moved up directly under their consolidated total tables (per user
    # request "after every total summary we have branches also"). The old
    # standalone sections that used to render at the very end of the report
    # have been removed — they would have duplicated the content.

    # v213.8 (19/05/2026): Switched user-facing timestamps from UTC to
    # Asia/Dubai (UTC+04:00, no DST). Nishka operates only in UAE; the
    # directors reading these PDFs are always in Dubai local time. UTC
    # labels caused confusion ("Snapshot generated 07:13 UTC" while the
    # user's clock said 11:13 AM — they thought the PDF was 4 hours old).
    _dubai_now = datetime.now(timezone.utc) + timedelta(hours=4)
    _dubai_label = _dubai_now.strftime('%d/%m/%Y %H:%M GST')

    footer_style = ParagraphStyle("Footer", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#94A3B8"))
    elements.append(Paragraph(f"Generated on {_dubai_label} | Nishka One", footer_style))

    # v213.2 (18/05/2026): "PDF expiry watermark" — on every page footer
    # render a small "Snapshot generated DD/MM/YYYY HH:MM · Refresh in
    # mobile for live numbers" line so directors who receive an old PDF
    # via WhatsApp / email instantly see whether the snapshot is fresh.
    # Drawn directly on the canvas (not as a flowable) so it sits in the
    # bottom margin without affecting flow.
    _snapshot_label = _dubai_label

    # v.pt30: running header — repeat the period + branch on EVERY page so
    # recipients don't have to scroll back to page 1 to see what the report
    # covers. Reuses the exact period_text + branch_text rendered on the cover.
    _running_header = f"{period_text}  \u00b7  {branch_text}"

    def _draw_watermark(canvas_, doc_):
        canvas_.saveState()
        _pw, _ph = canvas_._pagesize  # pt.431 — per-page size (landscape pages differ from doc_.pagesize)
        # Running header (top of every page): period + branches, in brand maroon.
        try:
            canvas_.setFont("Helvetica-Bold", 8)
            canvas_.setFillColor(colors.HexColor("#8B1A3A"))
            canvas_.drawCentredString(
                _pw / 2,
                _ph - 26,
                _running_header,
            )
        except Exception:
            pass
        canvas_.setFont("Helvetica", 7)
        canvas_.setFillColor(colors.HexColor("#94A3B8"))
        # Text along the bottom-centre of the page. A4 width = 595 pt, so
        # centre x = 297. Bottom margin starts at ~42 pt — draw at 24 pt
        # which is comfortably inside the printable area on Render's PDF
        # consumer apps.
        canvas_.drawCentredString(
            _pw / 2,
            18,
            f"Snapshot generated {_snapshot_label}  ·  Refresh in mobile for live numbers  ·  Page {canvas_.getPageNumber()}",
        )
        canvas_.restoreState()

    # pt.431 — two page templates: portrait (default) and landscape for the widest tables (see `_landscape`).
    from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame
    from reportlab.lib.pagesizes import landscape as _landscape_size
    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=15*mm, rightMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    _pw, _ph = A4
    doc.addPageTemplates([
        PageTemplate(id="portrait", frames=[Frame(15*mm, 15*mm, _pw - 30*mm, _ph - 30*mm, id="portrait_f")], onPage=_draw_watermark, pagesize=A4),
        PageTemplate(id="landscape", frames=[Frame(15*mm, 15*mm, _ph - 30*mm, _pw - 30*mm, id="landscape_f")], onPage=_draw_watermark, pagesize=_landscape_size(A4)),
    ])
    doc.build(elements)
    # Release the heavy `elements` flowable list immediately — it's a big
    # chunk of ParagraphStyle/Table objects that ReportLab clones during
    # rendering. Combined with explicit gc, this knocks ~30-40 MB off peak
    # RAM on the Render free tier (the user reported 502s every time).
    elements = None
    import gc as _gc_pdf
    _gc_pdf.collect()
    buf.seek(0)

    filename_raw = f"Sales_Report_{period_info.get('label', 'report').replace(' ', '_')}.pdf"
    # Strip non-ASCII characters so HTTP Content-Disposition header stays Latin-1 safe
    filename = filename_raw.encode("ascii", "ignore").decode("ascii")
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )
