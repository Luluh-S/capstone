# Mu'een web app with my OCR (local)

The team's web interface (`frontend/`, the Mu'een legal assistant) connected to my trained Arabic OCR through a small
local server (`backend/`). Everything runs on this computer: no cloud service, no account, nothing uploaded anywhere.

| Part | What it is |
|---|---|
| `frontend/` | `mueen-web.zip` of [Luluh-S/capstone](https://github.com/Luluh-S/capstone) at commit `fc673416f2fe208943977d3c072a41adbde31859` (zip sha256 `600784faf4fd17af4a032b0cb0ce74b844f65bd478a6f2bc3040b0c444370be8`), with the OCR changes listed below |
| `backend/page_reader.py` | the page reader of `ocr_training/Arabic_Page_OCR.ipynb` (version 1), copied unchanged |
| `backend/corrector.py` | the word corrector of `ocr_training/Arabic_OCR_Correction.ipynb` (version 4, ASL-4B), with runtime cancellation and model-identity safeguards |
| `backend/ocr_api.py` | the OCR server: upload checks, PDF pages, one document at a time, correction, progress |
| `run.py` | starts and stops both servers |

## Run it

This is the tested macOS/PNY local integration, not a portable or Azure deployment. The existing root
`frontend/` and `backend/` are unchanged. The notebooks are included as source with outputs stripped.

Use Python 3.11 and Node.js/npm. Create `.venv` at the repository root. The launcher also requires macOS
`launchctl`; optional ASL correction requires `/opt/homebrew/bin/llama-server`.
The PNY drive must be mounted at `/Volumes/PNYRP60PSSD`. The following pre-existing local assets are required
under its `TuwaiqGraduationProject/` directory and are deliberately not uploaded to GitHub:

- `models/arabic-line-ocr/ppocrv6-small-receipts-02068b73675a/model.safetensors` and the page detector used by Kraken.
- `cache/pydeps-ocr/` and `cache/pydeps-web/` (install using `ocr_training/requirements.txt` and
  `capstone_web/backend/requirements.txt`); the Python environment must also provide their runtime dependencies.
- `results/page_ocr_v1/frozen_pipeline.json` for the reader identity tests.
- For optional correction: `results/ocr_correction_v4/` with `frozen_correction.json`, `verdict.json`,
  `vocabulary.json`, and `model_checked.json`, plus the pinned ASL file at
  `/Volumes/PNYRP60PSSD/sanad-models/ASL-4B-v1.Q4_K_M.gguf`.

Obtain these assets from the project maintainer; a fresh clone alone cannot run OCR. Do not commit private
uploads, caches, weights or evaluation data. The published source does not include a fresh evaluation run.

```bash
.venv/bin/python capstone_web/run.py start      # then open http://127.0.0.1:3000
.venv/bin/python capstone_web/run.py status
.venv/bin/python capstone_web/run.py stop
```

In the app: **+** → **استخراج النص (OCR)** → choose a picture or a scanned PDF → send. The answer is the extracted
text in a box that can be corrected and copied. A picture attached to a normal question is read too.

Word correction is **off by default** because ASL-4B missed the receipt criterion in development testing. After
attaching a scan, check **Automatically correct words with ASL (experimental)** to enable it for that submission.
The app sends `?correct=1` when checked and `?correct=0` otherwise. Corrections can be wrong. When words change,
the answer lists the changes (`صضرف ← صرف`) and lets you view the original OCR text.

- Both servers listen on `127.0.0.1` only. Logs: `capstone_web/.run/ocr.log` and `web.log`.
- The page reader keeps about 4 GB of memory once it has read a page, and the language model about 3 GB. They
  are never loaded together: the reader runs in a process of its own that is ended before the language model starts
  and started again afterwards. Stop the servers when you are done.
- macOS runs them as two background jobs of this login (`local.mueen.ocr`, `local.mueen.web`), so they keep running
  after the terminal is closed, until `stop`, a logout or a restart. launchd restarts OCR after a crash signal and
  limits repeated starts to once every 30 seconds. If a start finds the PNY drive disconnected, reconnect the
  drive and run `start` again. Resubmit any upload that was interrupted by a crash.
- `run.py` always builds the pages for this local setup: the OCR on this computer and no RAG server, even when
  `frontend/.env.local` names one. To use a RAG server, start the frontend by hand as its own README says.

## What the OCR is

The recogniser is my exported line model `ppocrv6-small-receipts-02068b73675a` (checked against its sha256 when the
server starts). Lines are found by kraken's default detector and joined in reading order, exactly as in the page
notebook; `test_ocr_api.py` checks the copied reader against the checksum the notebook froze. A PDF page is turned
into a picture at 200 dpi first; that step is new here and was not part of the notebook's test.

Limits of one upload: 25 MB; a PDF of at most 10 pages; a picture of at most 40 megapixels and not wider than 1.8
times its height (one page per picture); PNG, JPEG, WebP, one-page TIFF, or PDF. A page takes about 5 seconds on this
Mac. A web page of any other site is refused by the OCR server; programs on this computer (curl, tests) are not.

## The word correction

My OCR was not trained on vowel marks, so it sometimes reads a mark as part of a letter (`عدداً` -> `عددأ`,
`صُرف` -> `صضرف`). The corrector, built and measured in `ocr_training/Arabic_OCR_Correction.ipynb`:

1. takes a word that is not in a vocabulary of the training texts;
2. makes candidates by one rule, "a mark can only add ink": a letter replaced by the plainer letter of the same
   shape (`أ` -> `ا`, `ئ` -> `ي`, `ث` -> `ت`, `ض` -> `ص` ...), or a letter dropped that repeats its neighbour;
3. asks ASL-4B (SAAI's `saai-sa/ASL-4B-v1`, Apache-2.0; the user's 4-bit file on the drive, checked by its sha256;
   on this computer, through `llama-server` on `127.0.0.1`) how likely the passage is with the OCR's word and with
   each candidate, and changes the word only when the model clearly prefers a candidate. Nothing is written for one
   particular word: `صضرف` gets `صرف` from the same rule as every other word, and the model decides from the sentence.

**The language model does not see the page.** It prefers the more likely Arabic text; it cannot verify what is
printed. A rare word or a name can be changed wrongly, and a wrong word that is itself a word is never noticed.
Never changed, by construction: digits, punctuation, spaces, any token holding a digit or a letter of another
script, words of fewer than four letters. Protected by a list (so only as far as the list goes): the six tokens
after `المادة`, `الفقرة`, `البند`, `رقم` and their forms, and negation words (`لا`, `لم`, `ليس`, `غير`, `عدم` ...
with their usual prefixes and endings), which are neither changed nor produced.

What the notebook measured with ASL-4B (version 4; development data only, no test line scored; threshold gain 4, lead 4,
chosen on 6 pages and frozen before the other numbers were computed):

| | before | corrected with ASL |
|---|---|---|
| 6 development pages not used to choose the threshold, word error rate on letters | 6.53 % | 4.99 % (31 good changes, 0 bad) |
| 12 development pages (one book; seen while the method was built) | 6.52 % | 5.04 % (63 good, 1 bad) |
| 50 receipts (development), character / word error rate, references in reading order (erratum) | 3.12 % / 11.46 % | 3.13 % / 11.56 % (0 good, 1 bad: `الإسم` -> `الاسم`) |
| correct text: 499 fresh line IDs, 20 legal sentences, 50 receipt references | | 1 of 2,235 words changed (`الإسم`) as run; in reading order 1 of 2,024 evaluated words, 16 receipt references (211 words) not run |
| the reported `صضرف`, typed into six sentences | | `صرف` in all six; the vowel mark of `صُرف` in none |
| digits, Latin letters, negation words, tokens after `المادة`/`رقم` | 2,882 items | 0 changed (as counts and in order) |

**The gate failed on one condition** (the receipts must not get worse): one receipt writes `الإسم`, the model
prefers the standard spelling `الاسم`, and the reference keeps the receipt's spelling. The gate was written before
ASL was run and was not changed afterwards, so the correction is offered on request only. ALLaM-7B (version 3) did
about as well on the same pages (4.94 %, 33 good, 1 bad); it is no longer used.

**Erratum (2026-12-08).** The run scored the receipts against `text_original`. On 37 of the 253 lines (20 receipts),
that text puts the words in a different order from the reading-order label the receipt benchmark scores against
(`readable(shown)`). Section 15 of the notebook scores the receipts again from the model's saved answers, without
running the model. The table above gives the result. The run's own figures, 9.65 % / 20.41 % before and
9.67 % / 20.50 % after, stay in `verdict.json`. The receipt condition still fails, so the decision stands. 16
reordered receipt references were never given to the model, so their correct-text result is not available. They hold
one suspect word, so the correct-text condition is met whatever they give. The protection check was repeated as an
ordered comparison, not as counts, and still finds nothing changed. The first run's receipt loader decoded every row
of the dataset file, test labels included, before it kept the development lines. Only development lines were
scored, and the loader now decodes development rows only. The 499 fresh correct lines are fresh row IDs, and one of
them repeats the text of an earlier line (`100%`, no Arabic word). Details are in
`results/ocr_correction_v4/erratum_receipt_references.json`.

**The vowel mark is not restored.** The corrector removes the extra letter; it never writes marks, so `صضرف` becomes
`صرف`, not `صُرف`.

Versions 1 to 3 used ALLaM-7B. The first changed too many correct words (6 of 1,061, mostly names) and its candidates
were narrowed; the second passed (2 of 1,975), and an independent review then found holes in its protections
(`المادة:السابغة` in one token, `وبالمادة`, `ولست`), which the third closes. Each version was judged on correct
text the earlier ones had not seen; the 12 development pages are the same for all three and were looked at while
the method was built. The misreading itself could not be reproduced from a picture (a rendered `صُرف` is read
correctly), so only the typed form is tested. The second error that was reported is not known.

**Time.** About 1.1 seconds per doubtful word (a page has 0 to about 15; at most 200 are checked in one document);
a development page took 7.85 s (median) to 26 s with the model running. Starting the model took 11 s from the file
cache and about 70 s from the drive (it reads at about 42 MB/s here, a USB 2 speed). One page through the API with
`?correct=1`: 95 s in all, against 15 s without the correction.

**Memory.** ASL mixes attention with recurrent layers; llama-server's default store of old prompts kept 250 to 700 MB
per prompt for it and the computer reset itself during the first run. The server is therefore started with
`--cache-ram 0`; it then stays at about 3 to 3.5 GB. If the language model cannot start (less than 4 GB of memory
free, or its file is missing) the OCR text is returned as it is, and the answer says that the words were not
checked.

## What it cannot do

These are the notebook's findings (section 14), not new measurements:

- It writes plain lines of text. Tables, columns, headings, footnotes and margins are not rebuilt, and two columns
  can come out in the wrong order.
- It was trained on printed lines and receipt lines. Handwriting, vowel marks (tashkeel), old typefaces and poor
  scans are read badly. On the 400 pages of the public Misraj-DocOCR test the notebook measured a character error
  rate of 22.6 % (relaxed, all pages) and 13.2 % on the median page.
- The detector can miss a line, split one, or take a stamp for a line. Small stray fragments can appear in the text.
- Word files and text files are not read by the OCR.

The laws assistant itself (the RAG of `hybrid_reema (1).ipynb`) is **not** connected: that notebook needs Google
Colab, the team's data on Google Drive and a GPU. Without it the app shows the team's sample answers, now marked
"إجابة تجريبية". With the OCR tool the answer is only the extracted text, never a sample.

## What changed in the frontend

- `components/AskBar.tsx`, `lib/files.ts`: the optional correction checkbox appears for attachments that OCR will read.
- `lib/api.ts`: `runOCR()` sends the correction choice, reads the progress stream and returns the text with page and line counts.
- `components/MueenApp.tsx`: scans are read one after another with progress. Retrying a submission reuses its correction choice.
- `components/Messages.tsx`, `app/globals.css`: the progress line, the editable right-to-left text box with a copy
  button, the note about machine reading, and the "sample answer" mark in demo mode.
- `lib/types.ts`, `lib/i18n.ts`: the new fields and the Arabic and English texts.

## Tests

```bash
.venv/bin/python capstone_web/run.py stop              # the tests load the models themselves
.venv/bin/python -m pytest capstone_web/backend -q     # 31 tests with the real OCR model and the real language model
cd capstone_web/frontend && npm run typecheck && npm run build
```

The API's own packages (`backend/requirements.txt`) are in `cache/pydeps-web` on the drive, next to the OCR packages.
