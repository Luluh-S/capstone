# OCR service (private Hugging Face Space, ZeroGPU)

The Azure backend is too small to run Kraken in time (a scan takes longer than Azure's 230 second limit), so OCR
runs on a free, private Hugging Face Space (Gradio, ZeroGPU hardware) instead. It is the backend's own `app/ocr.py`
and `models/arabic_best.mlmodel`, copied as they are; `app.py` only moves the model and Kraken's line finder to the
GPU while a scan runs.

The backend sends scans and PDFs there when `OCR_URL` is set (Word and txt are still read on the backend). It
calls the Space's `/read` endpoint with `gradio_client`. `OCR_URL` is the Space id (`user/name`). The Space is
private, so the backend also sends `OCR_TOKEN`, a Hugging Face read token. The website never talks to the Space.

ZeroGPU is free on a free account (verified email; Hugging Face may ask for an account older than 30 days). GPU
time is about 5 minutes a day on the token's account, and a scan uses a few seconds of it. When the quota runs out
or the Space is asleep, the chat says OCR is not ready, and Word, txt and text PDFs still work.

## Updating the Space

```powershell
python ocr_service/make_space.py
```

Then upload everything inside `ocr_service/space/` to the Space (Files → Add file → Upload files), keeping the
README.md the Space made. The Space builds by itself in a few minutes. Its page has a small form to try a scan by hand.
