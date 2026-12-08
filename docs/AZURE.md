# Hosting Muin on Azure for Students

Live now:

| Piece | Address | Azure service | Cost |
|---|---|---|---|
| Website (`frontend/`) | https://muinweb.z1.web.core.windows.net | Storage account `muinweb`, static website | a few cents/month |
| API (`backend/`) | https://muin-api-luluh.azurewebsites.net | App Service `muin-api-luluh`, plan `muin-plan` (B1 Linux, Python 3.12) | ~13 USD/month from the student credit |

Everything is in resource group `muin-rg`, region **UAE North**. The student subscription only allows
`uaenorth`, `polandcentral`, `centralindia`, `switzerlandnorth`, `italynorth`. Static Web Apps is not offered in
any of them, so the website is a Storage static website instead.

The database and logins stay on Supabase. The models stay on deep.sa, so no GPU is needed.

## The `az` command

Azure CLI was installed with pip (no admin). In a normal PowerShell window it is:

```powershell
& C:\Users\hp\AppData\Local\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Local\azcli\Scripts\python.exe -m azure.cli <command>
```

Below, `az` means that line. If you install the official Azure CLI (https://aka.ms/installazurecliwindows), plain `az` works.
Sign in once with `az login --use-device-code`.

## Add the deep.sa key (when it arrives)

```powershell
az webapp config appsettings set -g muin-rg -n muin-api-luluh --settings DEEPSA_API_KEY=YOUR_KEY -o none
```

The app restarts by itself. Check https://muin-api-luluh.azurewebsites.net/health → `"answer_model": true`.

## Deploy a new backend version

1. Make a zip of `backend/` with only `app/`, `data/`, `models/`, `muin_tools/`, `requirements.txt`
   (never `.env`, `tests/`, `__pycache__`).
2. Upload it:

```powershell
az webapp deploy -g muin-rg -n muin-api-luluh --src-path backend.zip --type zip --async true
```

3. Wait 15–20 minutes (Azure installs torch and Kraken). **Do not change settings or restart the app while it builds**:
   that restarts the build machine and the deploy fails with `No module named 'uvicorn'`.
   The `az` command itself may say 504 / failed; check `/health` instead.

Settings that are already set: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `MUIN_BOE_PATH`, `MUIN_MOJ_PATH`, `MUIN_DATA_DIR`,
`DEEPSA_CHAT_MODEL`, `USE_QUERY_REWRITE`, `KRAKEN_MODEL`, `ALLOW_GUESTS=true` (guests can ask; set false to require sign-in), `SCM_DO_BUILD_DURING_DEPLOYMENT=true`,
`CORS_ORIGINS=https://muinweb.z1.web.core.windows.net,http://localhost:3000`.
Start command: `gunicorn -k uvicorn.workers.UvicornWorker -w 1 --timeout 600 -b 0.0.0.0:8000 app.main:app`.

> If the backend restarts with "out of memory" when reading scans, move the plan to **B2** (Portal → App Service → Scale up).

## Deploy a new website version

From `frontend/` (needs Node.js 18.18+):

```powershell
$env:NEXT_PUBLIC_RAG_URL = 'https://muin-api-luluh.azurewebsites.net'
npm run build
az storage blob upload-batch --account-name muinweb -d '$web' -s out --overwrite --auth-mode key
```

## Supabase

Supabase → Authentication → URL Configuration → **Site URL** = `https://muinweb.z1.web.core.windows.net`.
The "confirm your email" links then open the site instead of `localhost:3000`.

## Keep the credit

- Portal → **Cost Management** → set a budget alert at 50 USD.
- Stop the backend when you don't need it: `az webapp stop -g muin-rg -n muin-api-luluh` (`az webapp start ...` to resume;
  the first request after a start takes ~1 minute while the laws load).
