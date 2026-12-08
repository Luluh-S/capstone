# muin_tools

Tools for Muin. Most of them do not need a model: same input gives the same output, and every result says
which article it came from. `rag.py` and `remote.py` are the step that asks the model, so their answers can
change from one run to the next, but every answer is checked against the law files.

| File | What it does |
|---|---|
| deadlines.py | Last day to appeal (commercial courts and insurance committees) |
| hijri.py | Hijri and Gregorian dates (Umm al-Qura), also "19 ذو الحجة 1447" |
| reminders.py | Which sessions and deadlines to remind the lawyer about today |
| masking.py | Hide names, IDs, phones, IBANs, deeds before any text leaves the device |
| citations.py | Check that an article exists and that the quoted text matches the law |
| not_found.py | Decide when Muin should answer "ما لقيت مصدر" |
| ocr_marks.py | Put [[ ]] around words the OCR is not sure about |
| access.py | Each lawyer sees only his own cases (saved in a JSON file) |
| audit_log.py | Append-only log of what happened in each case |
| text_utils.py | Arabic normalizing and reading article numbers from labels |
| rag.py | Answer a question from the MoJ and BoE articles: search (BM25), build the prompt, check the model's answer |
| remote.py | Send the masked question to the model server, and stop if a name or number is still in it |
| memo_types.py | The 18 memo types: their parts, the articles that require each part, deadlines, why a court rejects one |
| memo_check.py | Check any memo (drafted or written by the lawyer): required parts, every article, deadline, rules |
| memo_draft.py | Draft a memo part by part with the model; names and numbers never reach the model |
| memo_export.py | Save the memo as a right-to-left Word file, and as PDF when LibreOffice is installed |

## Answering with the model

`rag.answer_question()` does the whole step: mask, search, ask the model, check, unmask.
It takes the model as a function `generate(messages) -> text`, so the same code works with any server.

Two ways to run it:

1. **On Kaggle (testing).** Open `kaggle/muin_generation_kaggle.ipynb`, add a dataset with
   `moj_articles.jsonl` and this folder, pick 2x T4, Run All. It builds llama.cpp (about 40 min),
   downloads Qwen3.8-27B Q4_K_M, starts the server and asks 10 test questions.
   Everything runs inside Kaggle, so use test questions only, never real case data.
   The results of our run are in `kaggle/generation_results.json` (10/10 correct, 10/10 passed the check).

2. **From the lawyer's machine (real cases).** The model server runs in the cloud with an API key
   (`llama-server ... --api-key <key>`), and only the masked question leaves the machine:

```
set MUIN_SERVER_URL=https://<server address>
set MUIN_API_KEY=<key>
python ask_local.py --moj moj_articles.jsonl --boe laws_boe.jsonl --party "خالد العتيبي" "موكلي خالد العتيبي يسأل: متى يسقط الحق في الحضانة؟"
```

Run it from the folder that has `muin_tools` in it. If the question still has a party name
(even the first name alone), an ID, a phone or an IBAN after masking, nothing is sent.
Give every party name with `--party`, best filled from the case data, not typed by hand.
`--boe` is optional; without it only the MoJ file is used.

```python
from muin_tools.citations import load_articles
from muin_tools.rag import answer_question, build_index, load_laws
from muin_tools.remote import make_remote_generate

articles = load_articles("laws_boe.jsonl", "moj_articles.jsonl")     # or None for MoJ only
index = build_index(load_laws(moj_path="moj_articles.jsonl", boe_path="laws_boe.jsonl"))
generate = make_remote_generate("https://<server address>", "<key>", parties=["خالد العتيبي"])
result = answer_question("موكلي خالد العتيبي يسأل ...", index, articles, generate, parties=["خالد العتيبي"])
print(result["answer"], result["sources"], result["check"])
```

### Both laws files

`load_laws()` reads the MoJ file, the BoE file or both, and leaves out canceled articles, every
article of a law or regulation that is repealed as a whole (`law_status`), and rows that are not
articles (tables, "أولاً:" clauses). The two files name their fields differently;
`article_info(row)` reads a row from either one. In the BoE file `text` is the original text of an
amended article, so its `amendments` are added after it under `[تعديلات]` before the model sees it.
Long articles are cut to 1,500 characters in the prompt, but the cut is made in the old text,
never in the amendments.

### Using a teammate's search

Pass it as `search_fn`. It is called with the masked question and k, and has to return
`[(score, row), ...]` with rows as they are in the MoJ or BoE file:

```python
result = answer_question(question, None, articles, generate, parties=parties,
                         search_fn=lambda q, k: teammate_search(q, k))
```

`result["check"]["ok"]` is False when the answer cites an article that does not exist, one the model
was not given, a canceled one, or a quote that does not match. Show the problems to the lawyer.

## Memos

Muin drafts the memos a court asks for, part by part, and checks each one before the lawyer files it.

| Stage | Memos |
|---|---|
| Starting the case | statement_of_claim |
| During the case | defense_memo, rebuttal_memo, incidental_request, intervention, joinder_request, closing_memo |
| After the judgment | appeal, appeal_reply, cassation, cassation_reply, review_petition, interpretation_request |
| Criminal cases | criminal_appeal, criminal_cassation, criminal_review |
| Not filed with a court | legal_opinion, legal_notice |

The parts each memo must have come from the law itself, for example the Sharia Procedure Law art. 188
and the Implementing Regulation of Objection Methods (1445) art. 10 for an appeal: a memo without grounds
and requests is not accepted. The defense, rebuttal and closing memos, the legal opinion and the notice
have no article that sets their parts, so their parts follow common practice and the checker only warns.

```python
from muin_tools.memo_draft import draft_memo
from muin_tools.memo_export import export_memo

case = {
    "court": "المحكمة التجارية بالرياض",
    "case_number": "4470001234",
    "commercial": True,
    "delivered_date": "2026-12-01",          # the day the judgment copy was delivered
    "parties": [{"role": "المعترض", "name": "...", "id": "...", "agent": "..."},
                {"role": "المعترض ضده", "name": "...", "id": "..."}],
    "judgment": {"number": "...", "date": "1447/06/01", "court": "الدائرة التجارية الثانية"},
    "facts": "...",
    "points": "what the lawyer wants argued",
    "requests": [],                          # optional, the model writes them if empty
    "lawyer": "...",
}
draft = draft_memo("appeal", case, index, articles, generate)
print(draft["check"]["problems"], draft["check"]["warnings"], draft["todo"])
export_memo(draft, "appeal.docx")           # writes appeal.docx and appeal.pdf
```

How it keeps the case private: the parties, IDs, judgment number and signature are filled on the
lawyer's machine (`"writer": "form"` in memo_types.py). The model gets only the masked facts and notes,
with the parties as tokens like `[الطرف_أ] (المعترض)`. Use `make_remote_generate` from remote.py as
`generate`, and the leak check runs on every part before it is sent.

To check a memo the lawyer wrote himself:

```python
from muin_tools.memo_check import check_memo
result = check_memo(text, "cassation", articles, start_date="2026-12-01")
```

It reads articles in both forms, `[نظام المرافعات الشرعية، المادة 188]` and
`المادة (188) من نظام المرافعات الشرعية`, and flags a cassation memo that only refers back to the appeal
memo (regulation art. 42).

## Run the tests

```
pip install hijridate python-docx pytest hypothesis
python -m pytest muin_tools -q
# to also check every article in memo_types.py against the full law file:
MUIN_MOJ=moj_articles.jsonl python -m pytest muin_tools -q
```

## Examples

```python
from muin_tools.deadlines import appeal_deadline

result = appeal_deadline("2026-12-02")
print(result["last_day"], result["last_day_hijri"])   # 2027-01-03, Friday moved to Sunday
print(result["articles"])
print(result["warnings"])
```

```python
from muin_tools.citations import load_articles, check_citation

articles = load_articles("laws_boe.jsonl", "moj_articles.jsonl")
check_citation(articles, "نظام المحاكم التجارية", 79, "تكون المهلة المحددة للاستئناف ...")
```

```python
from muin_tools.masking import mask, unmask

text, mapping = mask(judgment_text, parties=["خالد العتيبي"])
text2, mapping = mask(memo_text, parties=["خالد العتيبي"], mapping=mapping)  # same tokens in the same case
```

## Holidays file

`holidays.txt`: one date per line (Hijri or Gregorian), lines starting with # are notes.
Without it the deadline only skips Friday and Saturday, and the result has a warning.

## Notes

- The start date always has to be checked by the lawyer from the deed or the notification.
- Labels like "أولاً:" in organizational arrangements are clauses, not articles, so citations.py skips them.
- When an article number has more than one text (renumbered articles, or one page holding a law and its regulation), `count` is more than 1 and the "حالياً" text comes first.
