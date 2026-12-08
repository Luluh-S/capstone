"""Save a drafted memo as a Word file (right to left Arabic) and, if LibreOffice is there, as PDF."""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from .memo_draft import TODO

FONT = "Traditional Arabic"
BODY_SIZE = 16
HEADING_SIZE = 18
TITLE_SIZE = 20

# elements that must come after w:bidi in a paragraph's properties, and after w:szCs in a run's
AFTER_BIDI = ("w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing",
              "w:mirrorIndents", "w:suppressOverlap", "w:jc", "w:textDirection", "w:textAlignment",
              "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr",
              "w:pPrChange")
AFTER_SZCS = ("w:highlight", "w:u", "w:effect", "w:bdr", "w:shd", "w:fitText", "w:vertAlign",
              "w:rtl", "w:cs", "w:em", "w:lang", "w:eastAsianLayout", "w:specVanish", "w:oMath")

WINDOWS_SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"


# ---------- right to left helpers ----------

def set_bidi(paragraph_properties):
    if paragraph_properties.find(qn("w:bidi")) is None:
        paragraph_properties.insert_element_before(OxmlElement("w:bidi"), *AFTER_BIDI)


def set_arabic_font(run_properties, font, size, bold=False):
    """Arabic is a "complex script" in Word, so it reads the cs font, size and bold."""
    fonts = run_properties.get_or_add_rFonts()
    for name in ("w:ascii", "w:hAnsi", "w:cs"):
        fonts.set(qn(name), font)
    for tag in ("w:sz", "w:szCs"):
        old = run_properties.find(qn(tag))
        if old is not None:
            run_properties.remove(old)
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(size * 2))
    run_properties.insert_element_before(sz, "w:szCs", *AFTER_SZCS)
    sz_cs = OxmlElement("w:szCs")
    sz_cs.set(qn("w:val"), str(size * 2))
    run_properties.insert_element_before(sz_cs, *AFTER_SZCS)
    if bold:
        run_properties.get_or_add_b()
        run_properties.get_or_add_bCs()
    run_properties.get_or_add_rtl()


def add_line(doc, text, font, size=BODY_SIZE, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
             keep_next=False, space_after=4):
    paragraph = doc.add_paragraph()
    set_bidi(paragraph._p.get_or_add_pPr())
    paragraph.alignment = align
    paragraph.paragraph_format.space_after = Pt(space_after)
    paragraph.paragraph_format.keep_with_next = keep_next

    # **bold** from the model becomes real bold, and the lawyer's to-do text is highlighted
    for piece_bold, piece in split_bold(text):
        run = paragraph.add_run(piece)
        set_arabic_font(run._r.get_or_add_rPr(), font, size, bold=bold or piece_bold)
        if TODO in piece:
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return paragraph


def split_bold(text):
    pieces = []
    for n, piece in enumerate(re.split(r"\*\*", text)):
        if piece:
            pieces.append((n % 2 == 1, piece))
    return pieces


def clean_line(line):
    """Model markdown that a court memo should not have, and citations written the way
    lawyers write them: the bracket form is only for the checker."""
    line = re.sub(r"^#+\s*", "", line.strip())
    line = re.sub(r"^[-*]\s+", "• ", line)
    line = re.sub(r"\[([^\[\]]+?)\s*[،,]\s*المادة\s*([^\[\]]+?)\]", r"(المادة \2 من \1)", line)
    return line


def add_page_number(section, font):
    paragraph = section.footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    set_arabic_font(run._r.get_or_add_rPr(), font, 12)
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            field = OxmlElement("w:fldChar")
            field.set(qn("w:fldCharType"), kind)
        else:
            field = OxmlElement("w:instrText")
            field.set(qn("xml:space"), "preserve")
            field.text = text
        run._r.append(field)


# ---------- the memo ----------

def build_docx(draft, font=FONT):
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)   # A4
    for side in ("left_margin", "right_margin"):
        setattr(section, side, Cm(2.5))
    section.top_margin = section.bottom_margin = Cm(2.2)
    add_page_number(section, font)

    # the default template leaves out the zoom percent that the Word schema asks for
    zoom = doc.settings.element.find(qn("w:zoom"))
    if zoom is not None and zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")

    for part in draft["sections"]:
        lines = [clean_line(line) for line in part["text"].split("\n")]
        lines = [line for line in lines if line]

        if part["title"] == "رأس المذكرة":
            for line in lines[:-1]:
                add_line(doc, line, font, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=0)
            add_line(doc, lines[-1], font, size=TITLE_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER,
                     space_after=12)
            continue

        add_line(doc, part["title"], font, size=HEADING_SIZE, bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT,
                 keep_next=True, space_after=6)
        if part["title"] == "الختام":
            align = WD_ALIGN_PARAGRAPH.CENTER
        elif part["writer"] == "form":
            align = WD_ALIGN_PARAGRAPH.RIGHT
        else:
            align = WD_ALIGN_PARAGRAPH.JUSTIFY
        for line in lines:
            add_line(doc, line, font, align=align)
    return doc


def find_soffice():
    for name in ("soffice", "libreoffice"):
        path = shutil.which(name)
        if path:
            return path
    if os.path.exists(WINDOWS_SOFFICE):
        return WINDOWS_SOFFICE
    return None


def to_pdf(docx_path):
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError("LibreOffice was not found, so no PDF was made. "
                           "Install LibreOffice, or open the Word file and save it as PDF.")
    out_dir = os.path.dirname(os.path.abspath(docx_path))
    pdf_path = os.path.splitext(os.path.abspath(docx_path))[0] + ".pdf"
    # an old PDF must never pass for the new one
    if os.path.exists(pdf_path):
        os.remove(pdf_path)

    # its own profile, so a LibreOffice window that is already open does not block the conversion
    profile = Path(tempfile.gettempdir(), "muin_libreoffice").as_uri()
    command = [soffice, f"-env:UserInstallation={profile}", "--headless", "--convert-to", "pdf",
               "--outdir", out_dir, docx_path]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=180)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"LibreOffice took more than 3 minutes. The Word file is saved: {docx_path}")
    except subprocess.CalledProcessError as error:
        details = error.stderr.decode(errors="ignore")[-300:]
        raise RuntimeError(f"No PDF was made. The Word file is saved: {docx_path}\n{details}")

    if not os.path.exists(pdf_path):
        raise RuntimeError(f"LibreOffice ran but made no PDF. The Word file is saved: {docx_path}")
    return pdf_path


def export_memo(draft, docx_path, pdf=True, font=FONT):
    """draft: the result of memo_draft.draft_memo. Returns the paths that were written."""
    build_docx(draft, font=font).save(docx_path)
    paths = {"docx": docx_path}
    if pdf:
        paths["pdf"] = to_pdf(docx_path)
    return paths
