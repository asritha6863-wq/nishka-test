"""pt.597 — a tutorial as a PDF (fpdf2 + HarfBuzz shaping, so Malayalam / Hindi letters join correctly) or a PowerPoint (python-pptx).
Every page / slide is marked confidential with the name of the person who downloaded it."""
import io
import os
import re

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(BACKEND, "fonts", "tutorial")
ASSETS = os.path.join(BACKEND, "tutorial_assets")
LOGO = os.path.join(BACKEND, "assets", "nishka_logo.png")
PINK, INK, GREY = (192, 67, 101), (45, 27, 35), (107, 114, 128)
LABEL = re.compile(r"\[\[(.+?)\]\]")
_FAMILY = {"ml": "NotoSansMalayalam", "hi": "NotoSansDevanagari"}


def plain(text: str) -> str:
    return LABEL.sub(r"\1", text or "")


def _pdf_fonts(pdf, lang: str) -> str:
    pdf.add_font("base", "", os.path.join(FONTS, "NotoSans-Regular.ttf"))
    pdf.add_font("base", "B", os.path.join(FONTS, "NotoSans-Bold.ttf"))
    fam = _FAMILY.get(lang)
    if not fam:
        return "base"
    pdf.add_font("script", "", os.path.join(FONTS, f"{fam}-Regular.ttf"))
    pdf.add_font("script", "B", os.path.join(FONTS, f"{fam}-Bold.ttf"))
    pdf.set_fallback_fonts(["base"], exact_match=False)
    return "script"


def build_pdf(doc: dict, lang_label: str, lang: str, prepared_by: str, date_ddmm: str) -> bytes:
    from fpdf import FPDF

    foot = f"Confidential — for the Nishka Jewellery team only · {lang_label} · prepared by {prepared_by} on {date_ddmm}"

    class PDF(FPDF):
        def footer(self):
            self.set_y(-12)
            self.set_font("base", size=7.5)
            self.set_text_color(*GREY)
            self.cell(170, 5, plain(foot), align="L")
            self.cell(0, 5, f"{self.page_no()}", align="R")

    pdf = PDF(format="A4")
    pdf.set_auto_page_break(True, margin=16)
    fam = _pdf_fonts(pdf, lang)
    pdf.set_text_shaping(True)
    md = lambda s: LABEL.sub(r"**\1**", s or "")  # noqa: E731
    total = len(doc["steps"])
    # cover
    pdf.add_page()
    pdf.set_fill_color(*PINK)
    pdf.rect(0, 0, 210, 70, style="F")
    if os.path.exists(LOGO):
        pdf.image(LOGO, x=18, y=16, h=16)
    pdf.set_xy(18, 40)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("base", "B", 11)
    pdf.cell(0, 8, f"NISHKA ONE · STEP-BY-STEP GUIDE · {lang_label}")
    pdf.set_xy(18, 86)
    pdf.set_text_color(*INK)
    pdf.set_font(fam, "B", 26)
    pdf.multi_cell(174, 13, doc["title"], new_x="LMARGIN", new_y="NEXT", align="L")
    pdf.set_x(18)
    pdf.set_font(fam, "", 13)
    pdf.set_text_color(*GREY)
    pdf.multi_cell(174, 8, doc["summary"], new_x="LMARGIN", new_y="NEXT", align="L")
    pdf.ln(8)
    pdf.set_font(fam, "", 11)
    pdf.set_text_color(*INK)
    for i, s in enumerate(doc["steps"], 1):
        pdf.set_x(18)
        pdf.multi_cell(174, 7.5, f"{i}.  {s['title']}", new_x="LMARGIN", new_y="NEXT", align="L")
    # one step per page: text left, the phone screen right
    for i, s in enumerate(doc["steps"], 1):
        pdf.add_page()
        img = os.path.join(ASSETS, s.get("image") or "")
        has_img = bool(s.get("image")) and os.path.exists(img)
        w = 100 if has_img else 174
        pdf.set_xy(18, 20)
        pdf.set_font("base", "B", 10)
        pdf.set_text_color(*PINK)
        tag = f"STEP {i} OF {total}" + ("  ·  MANAGERS" if s.get("who") == "managers" else "")
        pdf.cell(w, 6, tag, new_x="LMARGIN", new_y="NEXT")
        pdf.set_x(18)
        pdf.set_font(fam, "B", 20)
        pdf.set_text_color(*INK)
        pdf.multi_cell(w, 10, s["title"], new_x="LMARGIN", new_y="NEXT", align="L")
        pdf.ln(3)
        pdf.set_x(18)
        pdf.set_font(fam, "", 12.5)
        pdf.multi_cell(w, 7.4, md(s["body"]), new_x="LMARGIN", new_y="NEXT", align="L", markdown=True)
        if has_img:
            pdf.set_draw_color(229, 231, 235)
            pdf.rect(125, 18, 70, 151.5, round_corners=True, corner_radius=4)
            pdf.image(img, x=126, y=19, w=68)
    return bytes(pdf.output())


def _runs(par, text: str, size: int, color, lang: str, bold_all: bool = False):
    from pptx.dml.color import RGBColor
    from pptx.util import Pt
    from pptx.oxml.ns import qn
    parts = LABEL.split(text or "")
    for n, part in enumerate(parts):
        if not part:
            continue
        r = par.add_run()
        r.text = part
        r.font.size = Pt(size)
        r.font.bold = bold_all or n % 2 == 1
        r.font.color.rgb = RGBColor(*color)
        rpr = r._r.get_or_add_rPr()
        for tag, face in (("a:latin", "Calibri"), ("a:cs", "Nirmala UI")):
            el = rpr.find(qn(tag))
            if el is None:
                el = rpr.makeelement(qn(tag), {})
                rpr.append(el)
            el.set("typeface", face)


def build_pptx(doc: dict, lang_label: str, lang: str, prepared_by: str, date_ddmm: str) -> bytes:
    from PIL import Image
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    foot = f"Confidential — for the Nishka Jewellery team only · {lang_label} · prepared by {prepared_by} on {date_ddmm}"

    def box(slide, x, y, w, h):
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tb.text_frame.word_wrap = True
        return tb.text_frame

    def footer(slide, n):
        tf = box(slide, 0.6, 6.95, 12.1, 0.4)
        _runs(tf.paragraphs[0], foot + (f"   ·   {n}" if n else ""), 10, GREY, lang)

    s = prs.slides.add_slide(blank)
    band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(2.4))
    band.fill.solid()
    band.fill.fore_color.rgb = RGBColor(*PINK)
    band.line.fill.background()
    if os.path.exists(LOGO):
        s.shapes.add_picture(LOGO, Inches(0.7), Inches(0.55), height=Inches(0.8))
    tf = box(s, 0.7, 1.6, 12, 0.6)
    _runs(tf.paragraphs[0], f"NISHKA ONE · STEP-BY-STEP GUIDE · {lang_label}", 14, (255, 255, 255), lang, True)
    tf = box(s, 0.7, 2.9, 12, 1.6)
    _runs(tf.paragraphs[0], doc["title"], 40, INK, lang, True)
    tf = box(s, 0.7, 4.5, 12, 1.2)
    _runs(tf.paragraphs[0], doc["summary"], 20, GREY, lang)
    footer(s, 0)
    total = len(doc["steps"])
    for i, st in enumerate(doc["steps"], 1):
        s = prs.slides.add_slide(blank)
        img = os.path.join(ASSETS, st.get("image") or "")
        has_img = bool(st.get("image")) and os.path.exists(img)
        w = 7.9 if has_img else 12.1
        tf = box(s, 0.6, 0.5, w, 0.5)
        _runs(tf.paragraphs[0], f"STEP {i} OF {total}" + ("  ·  MANAGERS" if st.get("who") == "managers" else ""), 14, PINK, lang, True)
        tf = box(s, 0.6, 1.0, w, 1.4)
        _runs(tf.paragraphs[0], st["title"], 32, INK, lang, True)
        tf = box(s, 0.6, 2.45, w, 4.3)
        p = tf.paragraphs[0]
        p.line_spacing = 1.15
        _runs(p, st["body"], 20, INK, lang)
        if has_img:
            iw, ih = Image.open(img).size
            h = 6.6
            pic = s.shapes.add_picture(img, Inches(13.333 - 0.7 - h * iw / ih), Inches(0.35), height=Inches(h))
            pic.line.color.rgb = RGBColor(229, 231, 235)
            pic.line.width = Pt(1)
        footer(s, i)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()
