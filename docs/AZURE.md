# Hosting on Azure

| Part | Address | Azure service |
|---|---|---|
| Website | https://muinweb.z1.web.core.windows.net | Storage account `muinweb` (static website) |
| API | https://muin-api-luluh.azurewebsites.net | App Service `muin-api-luluh` on plan `muin-plan` (B1 Linux, Python 3.12) |

Both are in the resource group `muin-rg` in UAE North. Azure for Students only allows a few regions
(`uaenorth`, `polandcentral`, `centralindia`, `switzerlandnorth`, `italynorth`), and Static Web Apps isn't
available in any of them, which is why the website is a Storage static site.

Supabase still holds the database and accounts, and deep.sa runs the models. Kraken is too slow on the B1 plan
(a scan takes longer than Azure's 230 second limit), so scans are read on a free, private Hugging Face Space
with a GPU: see [OCR on Hugging Face](#ocr-on-hugging-face).

The commands below use the Azure CLI (https://aka.ms/installazurecliwindows). Sign in once with
`az login --use-device-code`.

## Updating the backend

1. Zip these from `backend/`: `app/`, `data/`, `fonts/`, `models/`, `muin_tools/`, `requirements.txt`.
   Leave out `.env` and `tests/`.
2. Upload it:

   ```powershell
   az webapp deploy -g muin-rg -n muin-api-luluh --src-path backend.zip --type zip --async true
   ```

3. Azure installs the packages, which takes 15–20 minutes. Don't change any settings or restart the app until it
   finishes, or the build fails. The `az` command sometimes reports a timeout even when it worked, so check
   https://muin-api-luluh.azurewebsites.net/health instead.

App settings: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `DEEPSA_API_KEY`, `MUIN_BOE_PATH`, `MUIN_MOJ_PATH`,
`MUIN_DATA_DIR`, `DEEPSA_CHAT_MODEL`, `USE_QUERY_REWRITE`, `KRAKEN_MODEL`, `ALLOW_GUESTS=true`,
`SCM_DO_BUILD_DURING_DEPLOYMENT=true`, `CORS_ORIGINS=https://muinweb.z1.web.core.windows.net,http://localhost:3000`,
`OCR_URL`, `OCR_TOKEN` and `ANTHROPIC_API_KEY` (optional: Claude reads scans Kraken can't).

Start command: `gunicorn -k uvicorn.workers.UvicornWorker -w 1 --timeout 600 -b 0.0.0.0:8000 app.main:app`

## OCR on Hugging Face

| | |
|---|---|
| Space | https://huggingface.co/spaces/luluh1234/muin-ocr (private) |
| Type | Gradio, ZeroGPU hardware (free) |
| What runs there | The backend's own `app/ocr.py` and `models/arabic_best.mlmodel`, unchanged |

The API sends scanned images and PDFs to the Space; Word, txt and text PDFs are still read on Azure. The website
never talks to the Space. A scan takes 5–20 seconds (longer when the Space has been asleep), and the free GPU time
is about 5 minutes a day. When it runs out or the Space is down, the chat says OCR isn't ready and the rest works.

### Setting it up

1. On Hugging Face, create a new Space: SDK **Gradio**, hardware **ZeroGPU**, visibility **Private**.
2. Build the Space's files and upload them, keeping the README.md the Space made:

   ```powershell
   python ocr_service/make_space.py
   ```

   Then upload everything inside `ocr_service/space/` (Files → Add file → Upload files). It builds in a few minutes.
3. Make a **Read** token: Hugging Face → Settings → Access Tokens.
4. In the Azure Portal → `muin-api-luluh` → Environment variables, add `OCR_URL` = the Space id
   (`luluh1234/muin-ocr`) and `OCR_TOKEN` = the token, then Apply. Do this only when no deploy is building.
5. Check: https://muin-api-luluh.azurewebsites.net/health shows `"ocr_scans": true`, and a scan in the chat comes
   back as text.

When `ocr.py` or the model changes, run step 2 again.

## Updating the website

From `frontend/`:

```powershell
$env:NEXT_PUBLIC_RAG_URL = 'https://muin-api-luluh.azurewebsites.net'
npm run build
az storage blob upload-batch --account-name muinweb -d '$web' -s out --overwrite --auth-mode key
az storage blob upload-batch --account-name muinweb -d '$web' -s out --pattern '*.html' --overwrite --auth-mode key --content-cache-control 'no-cache'
az storage blob upload-batch --account-name muinweb -d '$web' -s out --pattern '*.txt' --overwrite --auth-mode key --content-cache-control 'no-cache'
```

The last two lines upload the pages again with `Cache-Control: no-cache`, so browsers check for a new version on
every visit instead of showing an old copy after an update. The files under `_next/static/` get new names on every
build, so they can stay cached.

## Supabase

In Authentication → URL Configuration, the Site URL is `https://muinweb.z1.web.core.windows.net`, so the
links in confirmation and password-reset emails open the live site.

## Saving credit

Set a budget alert in Cost Management, and stop the API when it isn't needed:

```powershell
az webapp stop -g muin-rg -n muin-api-luluh
az webapp start -g muin-rg -n muin-api-luluh
```

After a start, the first question takes about a minute while the laws load.
