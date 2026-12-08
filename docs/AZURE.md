# Hosting on Azure

| Part | Address | Azure service |
|---|---|---|
| Website | https://muinweb.z1.web.core.windows.net | Storage account `muinweb` (static website) |
| API | https://muin-api-luluh.azurewebsites.net | App Service `muin-api-luluh` on plan `muin-plan` (B1 Linux, Python 3.12) |

Both are in the resource group `muin-rg` in UAE North. Azure for Students only allows a few regions
(`uaenorth`, `polandcentral`, `centralindia`, `switzerlandnorth`, `italynorth`), and Static Web Apps isn't
available in any of them, which is why the website is a Storage static site.

Supabase still holds the database and accounts, and deep.sa runs the models, so no GPU is needed.

The commands below use the Azure CLI (https://aka.ms/installazurecliwindows). Sign in once with
`az login --use-device-code`.

## Updating the backend

1. Zip these from `backend/`: `app/`, `data/`, `models/`, `muin_tools/`, `requirements.txt`.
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
`SCM_DO_BUILD_DURING_DEPLOYMENT=true`, and `CORS_ORIGINS=https://muinweb.z1.web.core.windows.net,http://localhost:3000`.

Start command: `gunicorn -k uvicorn.workers.UvicornWorker -w 1 --timeout 600 -b 0.0.0.0:8000 app.main:app`

## Updating the website

From `frontend/`:

```powershell
$env:NEXT_PUBLIC_RAG_URL = 'https://muin-api-luluh.azurewebsites.net'
npm run build
az storage blob upload-batch --account-name muinweb -d '$web' -s out --overwrite --auth-mode key
```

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
