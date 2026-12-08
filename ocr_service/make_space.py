"""Put together the folder to upload to the Hugging Face Space (Gradio, ZeroGPU): ocr_service/space/

The OCR code and model are copied from the backend as they are, so both always run the same OCR.
Run from the repo root:  python ocr_service/make_space.py
"""
import shutil
from pathlib import Path

here = Path(__file__).resolve().parent
backend = here.parent / "backend"
out = here / "space"

shutil.rmtree(out, ignore_errors=True)
(out / "app").mkdir(parents=True)
(out / "muin_tools").mkdir()
(out / "models").mkdir()

for name in ("app.py", "requirements.txt"):
    shutil.copy(here / name, out / name)
shutil.copy(here / "space_config.py", out / "app" / "config.py")
(out / "app" / "__init__.py").write_text("")
shutil.copy(backend / "app" / "ocr.py", out / "app" / "ocr.py")
(out / "muin_tools" / "__init__.py").write_text("")
shutil.copy(backend / "muin_tools" / "ocr_marks.py", out / "muin_tools" / "ocr_marks.py")
shutil.copy(backend / "models" / "arabic_best.mlmodel", out / "models" / "arabic_best.mlmodel")

for f in sorted(out.rglob("*")):
    if f.is_file():
        print(f.relative_to(out))
