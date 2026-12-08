"""The OCR Space (Gradio, ZeroGPU hardware).

It runs the backend's own app/ocr.py and models/arabic_best.mlmodel unchanged. On ZeroGPU the model and
Kraken's line finder are moved to the GPU here, so a scan takes seconds of the daily GPU quota, not minutes.
The backend calls it with gradio_client (api_name "/read"); the page is a small form to try a scan by hand.
"""
import functools

import gradio as gr
from kraken import blla

from app import ocr

try:
    import spaces  # only on Hugging Face ZeroGPU
except ImportError:
    spaces = None

ocr._recognizer()  # load the model at startup (ZeroGPU wants models placed at startup)
if spaces:
    ocr._model.to("cuda")
    blla.segment = functools.partial(blla.segment, device="cuda")
    gpu = spaces.GPU(duration=60)
else:
    def gpu(fn):
        return fn


@gpu
def read(path):
    if not path:
        return ""
    with open(path, "rb") as f:
        return ocr.extract_text(f.read(), path)


gr.Interface(read, gr.File(label="صورة أو PDF", type="filepath"), gr.Textbox(label="النص", lines=12),
             title="Mu'een OCR", flagging_mode="never", api_name="read").launch()
