# Landing page: legal review sheet

Every legal claim the landing page shows, where it came from, and what a lawyer still needs to confirm.
Checked against official sources on 2026-12-08. Nothing here is legal advice.

## 1. Claims to confirm

| # | Where on the page | What it says | Source checked | Result | Lawyer to confirm |
|---|---|---|---|---|---|
| 1 | Hero demo "عمالي", before/after card, scroll story | Labor Law Art. 77: compensation of 15 days' wage per year of service (open-ended contract), the rest of the term (fixed-term), at least two months' wage; the contract's own amount applies if it sets one | HRSD Labor Law page (current text, amended up to M/44 1446H) | Text matches | The answer wording in the "الحكم" line |
| 2 | Hero demo, source drawer | Art. 77 status shown as **معدّلة** | HRSD Labor Law PDF footnote: Art. 77 amended and reworded by Royal Decree M/46, 5/6/1436H | Correct | — |
| 3 | Hero demo "مرافعات" | Law of Sharia Procedure Art. 187: 30 days to object by appeal or review, 10 days in urgent matters; the right lapses after that | laws.boe.gov.sa, Law of Sharia Procedure | Text matches word for word | The "الحكم" line ("لك ثلاثون يومًا…") |
| 4 | Hero demo "مرافعات" | Art. 188: the objection is a memo filed with the court that issued the judgment, with the judgment, number, date, grounds, requests, signature | laws.boe.gov.sa | Text matches | — |
| 5 | Hero demo, memo scene | Arts. 187 and 188 status shown as **سارية** | laws.boe.gov.sa search view shows no repeal or amendment mark next to them | Looks right | Please confirm both are in force with no later change |
| 6 | Memo scene | The memo sentence "تعويضًا تقدّره هيئة تسوية الخلافات العمالية وفقًا للمادة (77)" is flagged as **old wording** | Matches Art. 77's text before the 1436H amendment (the current text has fixed amounts) | Correct | That the memo wording reads like a real lawyer's memo |
| 7 | Before/after wall | Labor Law Arts. 55, 56, 57, 74, 75, 76, 77 (some shortened, marked with "…") | HRSD Labor Law pages (current text; Art. 75 has the 60-day employer notice) | Text matches | — |

## 2. Important finding for the team (not the landing page)

The team corpus holds **the old text of Labor Law Art. 77**. The notebook's saved reranker output shows:

> نظام العمل - المادة السابعة والسبعون: إذا أنهي العقد لسبب غير مشروع كان للطرف الذي أصابه ضرر من هذا الإنهاء الحق في تعويض تقدره هيئة تسوية الخلافات العمالية … [تعديلات]

That is the wording from before 1436H. So the real app may answer Art. 77 questions with the repealed wording, while the landing page shows the current one. Worth checking how `boe_clean.jsonl` handles the "[تعديلات]" blocks: the article body may be the original text with amendments in a separate part. Other amended articles are likely affected too.

## 3. Numbers on the page (from the notebook's saved run)

| Number | Meaning | Notebook source |
|---|---|---|
| 20,431 | article rows: 4,851 MOJ + 15,580 BOE | cell 4 output |
| 23,799 | searchable chunks | cell 7 output |
| 1,196 | canceled articles kept out of answers | cell 4 output |
| 96% | right article in the top 5 (Hybrid + reranker, 150 questions) | cell 23 output |
| 77% | answer's "المصدر" names the right article | cell 31 output |
| 88% | out-of-scope questions refused (16 questions) | cell 33 output |

One mismatch to fix in the notebook: its text says "Canceled articles (2414 from MOJ and BOE)", but the run prints `canceled: 1196`. The page uses 1,196.

## 4. To refresh the numbers and the law map

```bash
python3 scripts/build_corpus_data.py --notebook "hybrid_reema (1).ipynb"
```

With the full corpus files from the team Drive, every law appears on the map, sized by its real article count:

```bash
python3 scripts/build_corpus_data.py --notebook "hybrid_reema (1).ipynb" --boe boe_clean.jsonl --moj judgments_clean.csv
```
