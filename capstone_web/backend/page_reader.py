"""The page reader of ocr_training/Arabic_Page_OCR.ipynb (version 1), made importable for the web API.

Importing this module needs the external drive: the packages (kraken, PyTorch), the model and temporary files are
on it, exactly as in the notebook. Use the project's .venv (Python 3.11, arm64); the packages are built for it.

The four functions under "copied from the notebook" are copied character for character from section 3 of the
notebook, and test_ocr_api.py checks them against the checksum the notebook froze (frozen_pipeline.json). They must
not be edited here: a changed reader is a new version, chosen and scored in the notebook first.
"""
import hashlib, io, logging, os, re, sys, tempfile, unicodedata, warnings
from pathlib import Path

ROOT = Path("/Volumes/PNYRP60PSSD/TuwaiqGraduationProject")   # external drive: packages, models, temporary files
MODEL = ROOT / "models" / "arabic-line-ocr" / "ppocrv6-small-receipts-02068b73675a" / "model.safetensors"
MODEL_SHA256 = "02068b73675a732e92bcd115328bce746c970316227faa7872b72e7fd4bd7874"
FROZEN = ROOT / "results" / "page_ocr_v1" / "frozen_pipeline.json"   # written by the notebook; read by the test only

if not MODEL.is_file():
    raise RuntimeError(f"The external drive is not available ({ROOT.parent} is not mounted, or the model is not on it). "
                       "Connect the PNY drive, wait until it shows in Finder, then start the OCR server again.")
os.environ["TMPDIR"] = tempfile.tempdir = str(ROOT / "cache" / "tmp")   # uploads are spooled there, not on the small internal disk
os.makedirs(tempfile.tempdir, exist_ok=True)
for folder in ("pydeps-ocr", "pydeps-web"):                   # kraken and PyTorch; FastAPI and pypdfium2 (see requirements.txt)
    sys.path.append(str(ROOT / "cache" / folder))             # appended: the packages of .venv keep priority
# kraken converts the line detector's Core ML file to PyTorch itself; Core ML's own notice about it needs no action
warnings.filterwarnings("ignore", message=".*You will not be able to run predict.*")

import torch
from PIL import Image, ImageOps
from kraken.configs import RecognitionInferenceConfig, SegmentationInferenceConfig
from kraken.containers import BBoxLine, Segmentation
from kraken.lib.bidi import get_display
from kraken.models import load_models
from kraken.tasks import SegmentationTaskModel

for library in ("kraken", "coremltools", "lightning.pytorch"):
    logging.getLogger(library).setLevel(logging.ERROR)

ARABIC_WORD = re.compile("[ء-غف-ي][ً-ٕ]*[ء-غف-ي]")   # two Arabic letters; marks between them allowed
SETTINGS = {"line_detector": {"text_direction": "horizontal-rl"}, "threads": 4}   # the values of the notebook's SETTINGS that the reader uses


# ---- copied from the notebook (section 3): do not edit ----

def readable(shown):
    """A line in reading order. `shown` is the network's text: the characters from left to right as on the paper."""
    turned = unicodedata.normalize("NFC", get_display(shown, base_dir="R"))
    return turned if ARABIC_WORD.search(turned) else unicodedata.normalize("NFC", shown)


def as_page(source):
    """A page picture (a path, or the bytes of a file) ready for reading: upright and in RGB. A phone photo stores its
    rotation next to the pixels; exif_transpose applies it."""
    return ImageOps.exif_transpose(Image.open(source)).convert("RGB")


def load_page_reader():
    """The page reader: a function picture -> list of lines in reading order. A line is {"box": [left, top, right,
    bottom], "shown": the network's text, "text": the line in reading order}, or {"error": ...} when it could not be read."""
    detector = SegmentationTaskModel.load_model()              # no file given: kraken's default detector
    detector_settings = SegmentationInferenceConfig(text_direction=SETTINGS["line_detector"]["text_direction"], accelerator="cpu", device="auto")
    network = load_models(str(MODEL), tasks=["recognition"])[0]
    network.prepare_for_inference(RecognitionInferenceConfig(accelerator="cpu", device="auto", batch_size=1,
                                                             num_line_workers=0, bidi_reordering=False))

    def read_line(picture):                                    # real_reader of the training notebook
        whole_image = Segmentation(type="bbox", imagename=None, text_direction="horizontal-lr", script_detection=False,
                                   lines=[BBoxLine(id="line", bbox=(0, 0, picture.width, picture.height))])
        return "".join(line.prediction for line in network.predict(picture, whole_image))

    def read_page(picture):
        lines = []
        for found in detector.predict(picture, detector_settings).lines:
            line = {}
            try:
                xs, ys = zip(*found.boundary)
                line["box"] = [max(0, int(min(xs))), max(0, int(min(ys))), min(picture.width, int(max(xs)) + 1), min(picture.height, int(max(ys)) + 1)]
                line["shown"] = read_line(picture.crop(line["box"]))
                line["text"] = readable(line["shown"])
            except Exception as problem:                       # one bad line does not lose the page: it is kept (with its box, if found) and counted
                line["error"] = repr(problem)
            lines.append(line)
        return lines
    return read_page


def page_text(lines):
    return "\n".join(line["text"] for line in lines if line.get("text"))


# ---- end of the copied functions ----


def load():
    """The page reader with the checked model: a function picture -> lines (see load_page_reader)."""
    with open(MODEL, "rb") as fh:
        if hashlib.file_digest(fh, "sha256").hexdigest() != MODEL_SHA256:
            raise RuntimeError("The model file on the drive is not the exported model of Part 5 (checksum differs).")
    torch.set_num_threads(SETTINGS["threads"])
    return load_page_reader()


# The reader keeps about 4 GB once it has read a page and never gives it back, so the web API runs it in a process of
# its own (these two functions), which can be ended to free that memory.
_read_page = None


def start_reader():
    """Runs once when the reader process starts: load the page reader."""
    global _read_page
    _read_page = load()


def read(source, widest):
    """One page, read in the reader process: ("lines", the lines of load_page_reader). `source` is the bytes of a picture
    file, or an RGB picture. ("unreadable", None) when the file cannot be decoded, ("too_wide", None) when the page is
    wider than `widest` times its height (the line detector's memory grows with the width)."""
    try:
        picture = as_page(io.BytesIO(source)) if isinstance(source, bytes) else source
    except Exception:
        return "unreadable", None
    return ("too_wide", None) if picture.width > widest * picture.height else ("lines", _read_page(picture))
