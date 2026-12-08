"""The memo as a PDF, laid out like the Word file (A4, the same margins, sizes and alignment).

It uses the website's font (IBM Plex Sans Arabic, OFL) and HarfBuzz text shaping, so Arabic letters join and
run right to left. No LibreOffice is needed, so it works on the Azure app as it is.
"""
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from muin_tools.memo_export import BODY_SIZE, HEADING_SIZE, TITLE_SIZE, clean_line

FONTS = Path(__file__).resolve().parent.parent / "fonts"
LINE = 1.75   # line height, as a multiple of the font size


class MemoPDF(FPDF):
    def footer(self):
        self.set_y(-15)
        self.set_font("plex", size=11)
        self.cell(0, 8, str(self.page_no()), align="C")


def build_pdf(draft) -> bytes:
    pdf = MemoPDF(format="A4", unit="mm")
    pdf.set_margins(25, 22, 25)
    pdf.set_auto_page_break(True, margin=22)
    pdf.add_font("plex", "", FONTS / "IBMPlexSansArabic-Regular.ttf")
    pdf.add_font("plex", "B", FONTS / "IBMPlexSansArabic-SemiBold.ttf")
    pdf.set_text_shaping(use_shaping_engine=True, direction="rtl", script="arab", language="ara")
    pdf.set_title(draft.get("name", "مذكرة"))
    pdf.add_page()

    def line(text, size=BODY_SIZE, bold=False, align="R", after=1.5):
        pdf.set_font("plex", "B" if bold else "", size)
        pdf.multi_cell(0, size * 0.3528 * LINE, text, align=align, markdown=not bold,
                       new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(after)

    for part in draft["sections"]:
        lines = [x for x in (clean_line(y) for y in part["text"].split("\n")) if x]
        if not lines:
            continue
        if part["title"] == "رأس المذكرة":
            for x in lines[:-1]:
                line(x, bold=True, align="C", after=0)
            line(lines[-1], size=TITLE_SIZE, bold=True, align="C", after=5)
            continue
        if pdf.will_page_break(HEADING_SIZE * 0.3528 * LINE * 2.5):   # keep a heading with its text
            pdf.add_page()
        line(part["title"], size=HEADING_SIZE, bold=True, after=1)
        align = "C" if part["title"] == "الختام" else "R"   # fpdf2 cannot justify right-to-left lines
        for x in lines:
            line(x, align=align)
    return bytes(pdf.output())
