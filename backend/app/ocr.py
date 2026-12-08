"""Text from the files a lawyer attaches.

- Word, txt and PDFs that have a text layer are read directly (fast, exact, no model).
- Scans (images, and PDF pages with no text layer) go through Kraken: blla finds the text lines,
  the recognition model (KRAKEN_MODEL, an Arabic .mlmodel) reads them.
- Words Kraken is not sure about (confidence under 70) are put inside [[ ]] (muin_tools.ocr_marks),
  so the model and the lawyer know not to trust them.
"""
import io
import threading

from muin_tools.ocr_marks import mark_low_confidence

from . import config

MAX_PAGES = 20
MIN_CHARS_PER_PAGE = 40          # less than this on a PDF page = a scan, so OCR it

_model = None
_model_lock = threading.Lock()


class OcrNotReady(Exception):
    pass


def kraken_ready():
    if not config.KRAKEN_MODEL:
        return False
    try:
        import kraken  # noqa: F401
    except ImportError:
        return False
    return True


def _recognizer():
    global _model
    with _model_lock:
        if _model is None:
            if not kraken_ready():
                raise OcrNotReady("Kraken not ready: pip install kraken and set KRAKEN_MODEL to an Arabic .mlmodel")
            from kraken.lib import models
            _model = models.load_any(config.KRAKEN_MODEL)
        return _model


def words_with_confidence(prediction, confidences):
    """'نص المادة' + one confidence per letter (0..1) -> [('نص', 93.0), ('المادة', 61.5)]."""
    words, letters, scores = [], [], []
    for ch, c in zip(prediction, list(confidences) + [1.0] * max(0, len(prediction) - len(confidences))):
        if ch.isspace():
            if letters:
                words.append((''.join(letters), 100 * sum(scores) / len(scores)))
            letters, scores = [], []
        else:
            letters.append(ch)
            scores.append(float(c))
    if letters:
        words.append((''.join(letters), 100 * sum(scores) / len(scores)))
    return words


def ocr_image(image):
    """PIL image -> text, one line per Kraken line, unsure words in [[ ]]."""
    from kraken import binarization, blla, pageseg, rpred
    model = _recognizer()
    image = image.convert('RGB')
    segmentation = blla.segment(image, text_direction='horizontal-rl')   # Arabic: lines read right to left
    if not segmentation.lines:
        # the baseline finder found nothing (eg a very clean or tiny image): try the older box segmenter
        image = binarization.nlbin(image)
        segmentation = pageseg.segment(image, text_direction='horizontal-rl')
    lines = []
    for record in rpred.rpred(model, image, segmentation):
        marked = mark_low_confidence(words_with_confidence(record.prediction, record.confidences))
        if marked:
            lines.append(marked)
    return '\n'.join(lines)


def pdf_text(data):
    """Text of each page, OCR for the pages that have none."""
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    pages = [(page.extract_text() or '').strip() for page in reader.pages[:MAX_PAGES]]
    scanned = [i for i, text in enumerate(pages) if len(text) < MIN_CHARS_PER_PAGE]
    if scanned:
        if not kraken_ready():
            if not any(pages):
                raise OcrNotReady("this PDF is a scan and Kraken is not ready")
        else:
            import pypdfium2
            pdf = pypdfium2.PdfDocument(data)
            for i in scanned:
                pages[i] = ocr_image(pdf[i].render(scale=300 / 72).to_pil())   # 300 dpi
    return '\n\n'.join(p for p in pages if p)


def docx_text(data):
    from docx import Document
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            parts.append(' | '.join(cell.text.strip() for cell in row.cells))
    return '\n'.join(parts)


def kind_of(data, name=''):
    name = name.lower()
    if data.startswith(b'%PDF'):
        return 'pdf'
    if data.startswith(b'PK') and name.endswith('.docx'):
        return 'docx'
    if data[:4] in (b'\x89PNG', b'II*\x00', b'MM\x00*') or data.startswith(b'\xff\xd8\xff') or data[:4] == b'RIFF':
        return 'image'
    if name.endswith(('.txt', '.md')):
        return 'txt'
    return None


def extract_text(data, name=''):
    """Any supported file -> text. Raises ValueError for other types, OcrNotReady for scans without Kraken."""
    kind = kind_of(data, name)
    if kind == 'pdf':
        return pdf_text(data)
    if kind == 'docx':
        return docx_text(data)
    if kind == 'txt':
        return data.decode('utf-8', errors='replace')
    if kind == 'image':
        if not kraken_ready():
            raise OcrNotReady("Kraken not ready: pip install kraken and set KRAKEN_MODEL to an Arabic .mlmodel")
        from PIL import Image
        return ocr_image(Image.open(io.BytesIO(data)))
    raise ValueError('unsupported file type (PDF, Word, txt or an image)')
