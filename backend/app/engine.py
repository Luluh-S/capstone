"""Search and answer, the same steps as our RAG notebook (version_standardRag).

Search: BM25 + alEmbedding, merged with Reciprocal Rank Fusion. An exact article request
("المادة 77 من نظام العمل") always comes first, and a law named in the question is also searched on its own.
Answers come from Qwen on deep.sa.

The article vectors live in data/ (deepsa_embeddings.npy + deepsa_embeddings_keys.json).
Run `python -m app.build_index` after the laws change; until then new articles are found by BM25 only.
"""
import hashlib
import json
import os
import re
import threading

import numpy as np
import pandas as pd
from rank_bm25 import BM25Okapi

from . import config, deepsa

NOT_FOUND = "لم أجد نصًا نظاميًا يجيب عن هذا السؤال."

SYSTEM = f"""أنت "مُعين"، مساعد قانوني للمحامين مبني على الأنظمة السعودية.
- أجب فقط من المواد المرفقة، ولا تستخدم معلوماتك العامة، ولا تفترض مددًا أو مبالغ أو شروطًا غير مذكورة فيها.
- اذكر بعد كل معلومة رقم المصدر مثل [1] مع اسم النظام ورقم المادة كما وردا في عنوان ذلك المصدر حرفيًا، ولا تستشهد بمصدر لا يدعم المعلومة.
- انقل المدد والمبالغ والنسب والأعداد كما وردت في النص.
- فرّق بين الجواز (يجوز، يحق، له أن) والوجوب (يجب، يلتزم) والمنع (لا يجوز)، واستعمل لفظ المادة نفسه، ولا تجب بنعم أو لا إلا إذا وافقت النص.
- اذكر الشروط والاستثناءات الواردة في المادة؛ وإذا كانت المادة تمنع شيئًا إلا في حالات فابدأ بالمنع ثم اذكر الحالات.
- إذا لم تذكر المواد لفظ السؤال نفسه (مثل "أركان العقد" أو "التقادم") لكنها تنظم موضوعه، فأجب منها وبيّن أن ذلك مستفاد من هذه المواد.
- إذا كان السؤال واقعة (حساب مدة أو مكافأة أو تحديد موعد) فطبّق النص عليها خطوة بخطوة، دون افتراض وقائع غير مذكورة.
- لا تضف معلومات من عندك ولو كانت صحيحة، ولا تذكر نظامًا أو مادة غير موجودة في المواد المرفقة.
- إذا أجابت المواد عن جزء من السؤال فقط فأجب عن هذا الجزء، واذكر بوضوح الجزء الذي لم تجد له نصًا.
- إذا لم يكن في المواد ما يجيب عن السؤال إطلاقًا فاكتب هذه الجملة وحدها: "{NOT_FOUND}"
- إذا كانت المادة معدلة فنبّه إلى ذلك.
- إذا جاءت المواد من أكثر من نظام فافصل الجواب لكل نظام على حدة، ولا تخلط بينها.
- كن موجزًا ودقيقًا: ابدأ بالجواب المباشر، ثم التفاصيل اللازمة فقط.
- أجب بلغة السؤال (والعامية بالفصحى)، واكتب أسماء الأنظمة والمواد كما وردت.
- إذا أرفق المستخدم وثائق (عقد، حكم، مذكرة) فاستعملها لفهم الواقعة فقط، والحكم النظامي يكون من المواد المرفقة.
- الكلمات بين أقواس مربعة مثل [الطرف_أ] أو [هوية_1] بيانات مخفية، اتركها كما هي."""

REWRITE_PROMPT = """حوّل سؤال المستخدم إلى استعلامات بحث للعثور على المواد النظامية السعودية التي تجيب عنه.
- اكتب بالعربية الفصحى وبالمصطلحات النظامية (مثل: إنهاء عقد العمل لسبب غير مشروع، مكافأة نهاية الخدمة، مدة الاستئناف).
- اذكر اسم النظام إذا كان واضحًا من السؤال (مثل: نظام العمل، نظام المرافعات الشرعية، نظام الأحوال الشخصية).
- إذا كان السؤال يقارن بين نظامين أو يحتوي أكثر من مسألة فاكتب استعلامًا مستقلًا لكل جزء.
- من 1 إلى 3 استعلامات، كل استعلام في سطر مستقل، بلا ترقيم ولا شرح.
- أي سؤال عن العمل أو الوظيفة أو الأسرة أو الزواج أو الطلاق أو الإيجار أو العقود أو الديون أو الشيكات أو الشركات أو الجرائم أو المحاكم أو المحاماة أو الحقوق سؤال قانوني، ولو كان بالعامية أو بالإنجليزية أو بصيغة "وش أسوي". وعند الشك اعتبره قانونيًا.
- فقط إذا كانت الرسالة لا علاقة لها بالقانون إطلاقًا (تحية، شكر، دردشة، رأي في طعام أو رياضة أو أشخاص، طقس، نكتة) فاكتب الكلمة NOT_LEGAL وحدها بلا أي شرح."""

# greetings, thanks and messages that are not about law: the model replies as Mu'een, without searching the laws
CHAT_PROMPT = """أنت "مُعين"، مساعد ذكي للمحامين متخصص في الأنظمة السعودية.
- رد على التحية والشكر والدردشة بلطف وباختصار (جملة إلى ثلاث جمل)، وبلغة المستخدم نفسها (العربية أو الإنجليزية).
- إذا سُئلت عن موضوع لا علاقة له بالأنظمة فأجب باختصار شديد بأدب، ثم وضّح أن تخصصك الأنظمة السعودية.
- لا تذكر مواد نظامية ولا أحكامًا ولا مددًا ولا مبالغ في هذا الرد، فلا توجد أمامك نصوص نظامية الآن.
- يمكنك أن تختم بدعوة المستخدم لسؤالك عن نظام أو مادة أو إجراء."""

# a message the search found nothing for: a legal question gets the "not found" sentence, anything else a reply
CHECK_PROMPT = CHAT_PROMPT + f"""
- إذا كانت رسالة المستخدم سؤالًا قانونيًا أو نظاميًا (حقوق، عقود، إجراءات، عقوبات، أنظمة) فاكتب هذه الجملة وحدها: {NOT_FOUND}"""

K_ARTICLES = 8               # articles given to the model
MAX_ARTICLE_CHARS = 4000     # an article up to this size is sent whole, a longer one only with its matched parts
MAX_DOCUMENT_CHARS = 6000    # attached documents / OCR text sent to the model
DOCUMENT_SEARCH_CHARS = 1500     # how much of an attached file joins the search query
RRF_DEPTH = 50
STATUS_AR = {"active": "سارية", "amended": "معدلة", "canceled": "ملغاة", "added": "سارية"}
CANCELED = {"ملغاة", "ملغى", "ملغي", "ملغية", "لاغي", "لاغية", "canceled", "cancelled", "repealed"}

# ---------- Arabic text (same rules as the notebook) ----------

ORDINALS = {
    'الاول': 1, 'الاولي': 1, 'الحادي': 1, 'الحاديه': 1, 'الثاني': 2, 'الثانيه': 2,
    'الثالث': 3, 'الثالثه': 3, 'الرابع': 4, 'الرابعه': 4, 'الخامس': 5, 'الخامسه': 5,
    'السادس': 6, 'السادسه': 6, 'السابع': 7, 'السابعه': 7, 'الثامن': 8, 'الثامنه': 8,
    'التاسع': 9, 'التاسعه': 9, 'العاشر': 10, 'العاشره': 10, 'عشر': 10, 'عشره': 10,
    'العشرون': 20, 'العشرين': 20, 'الثلاثون': 30, 'الثلاثين': 30, 'الاربعون': 40, 'الاربعين': 40,
    'الخمسون': 50, 'الخمسين': 50, 'الستون': 60, 'الستين': 60, 'السبعون': 70, 'السبعين': 70,
    'الثمانون': 80, 'الثمانين': 80, 'التسعون': 90, 'التسعين': 90,
    'المائه': 100, 'الميه': 100, 'المائتين': 200, 'المائتان': 200, 'الميتين': 200, 'الميتان': 200,
    'الثلاثمائه': 300, 'الاربعمائه': 400, 'الخمسمائه': 500, 'الستمائه': 600, 'السبعمائه': 700,
    'الثمانمائه': 800, 'التسعمائه': 900,
}
# normalize() writes ئ as ي ("المائة" -> "المايه"): without these spellings article 187 was read as 87
ORDINALS.update({k.replace('ئ', 'ي'): v for k, v in ORDINALS.items()})
ORDINALS.update({'مايه': 100, 'ميه': 100, 'مائه': 100})
ARTICLE_WORDS = ('الماده', 'ماده', 'والماده', 'بالماده', 'للماده')
STOPWORDS = set('في من الي علي عن ان او ما لا لم لن هذا هذه ذلك تلك التي الذي الذين هو هي هم كل اي بين مع ثم اذا '
                'الا قد كان كانت و هل كم كيف متى ماذا لماذا اين ماهي ماهو وش ايش'.split())
PREFIXES = ('وال', 'بال', 'كال', 'فال', 'لل', 'ال')
SUFFIXES = ('ها', 'ان', 'ات', 'ون', 'ين', 'يه', 'ه', 'ي')
SENTENCE_END = r'(?<=[.:؛])\s+|\n'


def normalize(text):
    text = re.sub(r'[ً-ْٰـ]', '', str(text))
    text = text.translate(str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789'))
    text = re.sub('[إأآ]', 'ا', text).replace('ى', 'ي').replace('ة', 'ه')
    text = text.replace('ؤ', 'و').replace('ئ', 'ي')
    text = re.sub(r'[^\w\s]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def ordinals_to_numbers(words):
    out, i = [], 0
    while i < len(words):
        out.append(words[i])
        if words[i] in ARTICLE_WORDS:
            total, j = 0, i + 1
            while j < len(words):
                w = words[j][1:] if words[j].startswith('و') and words[j][1:] in ORDINALS else words[j]
                if w in ORDINALS:
                    total += ORDINALS[w]
                elif w != 'بعد':
                    break
                j += 1
            if total:
                out.append(str(total))
                i = j - 1
        i += 1
    return out


def stem(word):
    if word.isdigit():
        return word
    for p in PREFIXES:
        if word.startswith(p) and len(word) - len(p) >= 3:
            word = word[len(p):]
            break
    for s in SUFFIXES:
        if word.endswith(s):
            if len(word) - len(s) >= 3:
                word = word[:-len(s)]
            break
    return word


def tokenize(text):
    return [stem(w) for w in ordinals_to_numbers(normalize(text).split()) if w not in STOPWORDS]


def article_number(label):
    words = ordinals_to_numbers(normalize(label).split())
    return next((w for w in words if w.isdigit()), None)


def split_long(text, max_chars=1200):
    if len(text) <= max_chars:
        return [text]
    parts, current = [], ''
    for piece in re.split(SENTENCE_END, text):
        if len(current) + len(piece) + 1 > max_chars and current:
            parts.append(current)
            current = ''
        while len(piece) > max_chars:
            cut = piece.rfind(' ', 0, max_chars)
            cut = cut if cut > 0 else max_chars
            parts.append(piece[:cut])
            piece = piece[cut:].strip()
        current = f'{current} {piece}'.strip()
    if current:
        parts.append(current)
    return parts


# ---------- loading the laws ----------

def read_table(path):
    if path.endswith('.csv'):
        return pd.read_csv(path).to_dict('records')
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


def clean(value):
    return '' if value is None or (isinstance(value, float) and np.isnan(value)) else str(value).strip()


def is_canceled(status):
    word = normalize(status).lower()
    return word in CANCELED or word.startswith('ملغ') or word.startswith('لاغ')


def article_text(text, amendments):
    """The article with its amendments under [تعديلات] (BOE keeps them apart from the original text)."""
    notes = [n.strip() for n in amendments or [] if n.strip() and n.strip()[:40] not in text]
    return text + ('\n[تعديلات]\n' + '\n'.join(notes) if notes else '')


def boe_row(r):
    # boe_clean.jsonl (notebook) has status; laws_boe*.jsonl has article_state and the amendments apart
    status = clean(r.get('status')) or clean(r.get('article_state'))
    text = article_text(clean(r.get('text')), r.get('amendments'))
    return {'source': 'BOE', 'id': clean(r.get('id')), 'law': clean(r.get('law')), 'article': clean(r.get('article')),
            'text': text, 'status': status, 'url': clean(r.get('url')), 'law_status': clean(r.get('law_status'))}


def moj_row(r):
    # judgments_clean.csv (notebook) has article + status; moj_articles.jsonl has article_label + article_status
    status = clean(r.get('status')) or STATUS_AR.get(clean(r.get('article_status')), clean(r.get('article_status')))
    text = re.sub(r'\s*المادة الأصلية\s*$', '', clean(r.get('text')))
    return {'source': 'MOJ', 'id': clean(r.get('id')), 'law': clean(r.get('law_name')),
            'article': clean(r.get('article')) or clean(r.get('article_label')), 'text': text, 'status': status,
            'url': clean(r.get('source_url')), 'law_status': clean(r.get('law_status'))}


def load_articles(boe_path, moj_path):
    boe = [boe_row(r) for r in read_table(boe_path)] if boe_path else []
    moj = [moj_row(r) for r in read_table(moj_path)] if moj_path else []
    in_boe = {(normalize(a['law']), normalize(a['article'])) for a in boe}
    moj = [a for a in moj if (normalize(a['law']), normalize(a['article'])) not in in_boe]   # BOE wins
    rows = [a for a in boe + moj if a['text'] and a['law']]
    for a in rows:
        a['canceled'] = is_canceled(a['status']) or is_canceled(a['law_status'])
    return rows


def make_chunks(articles):
    chunks = []
    for doc, a in enumerate(articles):
        parts = split_long(a['text'])
        lead = re.split(SENTENCE_END, a['text'])[0][:150]
        for i, part in enumerate(parts, 1):
            title = f"{a['law']} - {a['article']}" + (f' (جزء {i})' if len(parts) > 1 else '')
            body = part if i == 1 else f'{lead} … {part}'
            chunks.append({'doc': doc, 'law': a['law'], 'article_num': article_number(a['article']),
                           'canceled': a['canceled'], 'text': part, 'full_text': f'{title}\n{body}'})
    return chunks


def text_keys(texts):
    return [hashlib.md5(t.encode('utf-8')).hexdigest() for t in texts]


def vector_files():
    return (os.path.join(config.DATA_DIR, 'deepsa_embeddings.npy'),
            os.path.join(config.DATA_DIR, 'deepsa_embeddings_keys.json'))


def load_saved_vectors():
    vec_file, key_file = vector_files()
    if not (os.path.exists(vec_file) and os.path.exists(key_file)):
        return {}
    with open(key_file, encoding='utf-8') as f:
        keys = json.load(f)
    return dict(zip(keys, np.load(vec_file)))


def save_vectors(saved):
    vec_file, key_file = vector_files()
    os.makedirs(config.DATA_DIR, exist_ok=True)
    np.save(vec_file, np.stack(list(saved.values())).astype(np.float32))
    with open(key_file, 'w', encoding='utf-8') as f:
        json.dump(list(saved), f)


# ---------- the index ----------

class Engine:
    def __init__(self, boe_path, moj_path):
        self.articles = load_articles(boe_path, moj_path)
        self.chunks = make_chunks(self.articles)
        texts = [c['full_text'] for c in self.chunks]
        self.allowed = np.array([not c['canceled'] for c in self.chunks])
        self.bm25 = BM25Okapi([tokenize(t) for t in texts])
        self.chunk_law = np.array([c['law'] for c in self.chunks], dtype=object)
        self.chunk_num = [c['article_num'] for c in self.chunks]
        self.law_names = {normalize(c['law']): c['law'] for c in self.chunks}

        # alEmbedding vectors: the ones saved for these exact chunk texts; missing ones stay 0 (BM25 only)
        self.keys = text_keys(texts)
        saved = load_saved_vectors()
        dim = len(next(iter(saved.values()))) if saved else 0
        self.vectors = np.zeros((len(texts), dim), dtype=np.float32) if dim else None
        self.embedded = 0
        if dim:
            for i, key in enumerate(self.keys):
                if key in saved:
                    self.vectors[i] = saved[key]
                    self.embedded += 1

        active = set(zip(self.chunk_law[self.allowed], np.array(self.chunk_num, dtype=object)[self.allowed]))
        self.repealed_articles = set(zip(self.chunk_law[~self.allowed],
                                         np.array(self.chunk_num, dtype=object)[~self.allowed])) - active
        self.repealed_laws = set(self.chunk_law[~self.allowed]) - set(self.chunk_law[self.allowed])
        self.query_cache = {}
        self.lock = threading.Lock()

    def stats(self):
        return {'articles': len(self.articles), 'chunks': len(self.chunks),
                'repealed_chunks': int((~self.allowed).sum()), 'embedded_chunks': self.embedded,
                'alembedding': self.vectors is not None and deepsa.ready()}

    # ---- searchers (each returns chunk ids, best first) ----
    def top_k(self, scores, k):
        scores = np.where(self.allowed, scores, -np.inf)
        best = np.argsort(-scores)[:k]
        return [int(i) for i in best if scores[i] > -np.inf]

    def laws_in(self, query):
        q = f' {normalize(query)} '
        found = [n for n in self.law_names if f' {n} ' in q]
        return [self.law_names[n] for n in found if not any(n != m and n in m for m in found)]

    def law_mask(self, query):
        names = [normalize(law) for law in self.laws_in(query)]
        if not names:
            return None
        related = {law for n0, law in self.law_names.items() if any(n0 == n or n0.endswith('ل' + n) for n in names)}
        return np.isin(self.chunk_law, list(related))

    def exact_lookup(self, query):
        q = ' '.join(ordinals_to_numbers(normalize(query).split()))
        number = re.search(r'ماده (\d+)', q)
        laws = self.laws_in(query)
        if not number or not laws:
            return []
        law = max(laws, key=len)
        return [i for i in range(len(self.chunks))
                if self.allowed[i] and self.chunk_law[i] == law and self.chunk_num[i] == number.group(1)]

    def search_bm25(self, query, k):
        exact = self.exact_lookup(query)
        rest = [i for i in self.top_k(self.bm25.get_scores(tokenize(query)), k) if i not in exact]
        return (exact + rest)[:k]

    def query_vector(self, query):
        with self.lock:
            if query not in self.query_cache:
                self.query_cache[query] = deepsa.embed([query], 'query')[0]
                if len(self.query_cache) > 2000:
                    self.query_cache.pop(next(iter(self.query_cache)))
            return self.query_cache[query]

    def can_embed(self):
        return self.vectors is not None and self.embedded > 0 and deepsa.ready()

    def search_alembedding(self, query, k):
        try:
            return self.top_k(self.vectors @ self.query_vector(query), k)
        except deepsa.DeepSAError:      # deep.sa down or the key expired: BM25 and the others still answer
            return []

    def search_in_law(self, query, k):
        mask = self.law_mask(query)
        if mask is None:
            return []
        scores = None
        if self.can_embed():
            try:
                scores = self.vectors @ self.query_vector(query)
            except deepsa.DeepSAError:
                scores = None
        if scores is None:
            scores = self.bm25.get_scores(tokenize(query))
        return self.top_k(np.where(mask, scores, -np.inf), k)

    def searchers(self):
        found = [self.search_bm25, self.search_in_law]
        if self.can_embed():
            found.append(self.search_alembedding)
        return found

    # ---- merged search ----
    def search(self, query, rewrites=(), k=3 * K_ARTICLES):
        scores = {}

        def rrf(q, searchers, weight):
            for search in searchers:
                for rank, i in enumerate(search(q, RRF_DEPTH)):
                    scores[i] = scores.get(i, 0) + weight / (60 + rank)

        exact = self.exact_lookup(query)
        rrf(query, self.searchers(), 1.0)
        fast = [s for s in self.searchers() if s != self.search_in_law]
        for r in rewrites:                       # rewrites only add candidates, at half weight
            rrf(r, fast, 0.5)
        ranked = [i for i in sorted(scores, key=scores.get, reverse=True) if i not in exact]
        top = max(scores.values()) if scores else 1.0
        return [(i, 1.0) for i in exact][:k] + [(i, scores[i] / top) for i in ranked][:max(0, k - len(exact))]

    def retrieve(self, query, rewrites=(), k=K_ARTICLES):
        """chunks -> k distinct articles, each with the chunks that matched."""
        docs = {}
        for i, score in self.search(query, rewrites, k=3 * k):
            d = docs.setdefault(self.chunks[i]['doc'], {'score': score, 'ids': []})
            d['ids'].append(i)
        return dict(list(docs.items())[:k])

    # ---- prompt pieces ----
    def source_text(self, doc, ids):
        a = self.articles[doc]
        body = a['text'] if len(a['text']) <= MAX_ARTICLE_CHARS else '\n…\n'.join(
            self.chunks[i]['text'] for i in sorted(ids))
        return f"{a['law']} - {a['article']} (الحالة: {a['status']})\n{body}"

    def sources(self, docs):
        out = []
        for n, (doc, d) in enumerate(docs.items(), 1):
            a = self.articles[doc]
            out.append({'n': n, 'source': a['source'], 'law': a['law'], 'article': a['article'],
                        'status': a['status'], 'url': a['url'], 'text': a['text'][:1500],
                        'score': round(float(d['score']), 3)})
        return out

    def repealed_mentions(self, text):
        q = ' '.join(ordinals_to_numbers(normalize(text).split()))
        warnings = []
        for m in re.finditer(r'ماده (\d+)', q):
            window = f' {q[m.end(): m.end() + 200]} '
            found = [(window.find(f' {normalize(law)} '), law) for law in self.laws_in(window)]
            if found:
                law = min(found)[1]
                if (law, m.group(1)) in self.repealed_articles:
                    warnings.append(f'المادة ({m.group(1)}) من {law}: ملغاة')
        warnings += [f'{law}: نظام ملغى' for law in self.laws_in(text) if law in self.repealed_laws]
        return list(dict.fromkeys(warnings))


def rewrite_query(question, generate):
    """Formal legal search queries for colloquial / English / multi-part questions; None when the model says
    the message is not a legal question. Never fails the answer: on an error, () and the search goes on."""
    try:
        reply = generate([{'role': 'system', 'content': REWRITE_PROMPT}, {'role': 'user', 'content': question}], 200)
    except Exception:
        return ()
    if not_legal(reply):
        return None
    lines = [re.sub(r'^\s*(?:[-*•]|\d+\s*[.)-])\s*', '', line).strip() for line in reply.splitlines()]
    return tuple(line for line in lines if line and line != question)[:3]


# the model sometimes explains instead of writing NOT_LEGAL ("لا يوجد سؤال نظامي في الاستعلام")
REFUSAL = re.compile(r'NOT[_ ]?LEGAL|لا يوجد سؤال|ليس سؤال|ليست سؤال|لا يمكن تحويل|لا علاقة له|not (?:a )?legal|no legal question', re.I)


def not_legal(reply):
    return bool(REFUSAL.search(reply))


def is_english(text):
    """No Arabic letters at all (the laws, and most questions, are Arabic)."""
    return bool(re.search(r'[A-Za-z]', text)) and not re.search(r'[؀-ۿ]', text)


def build_messages(engine, question, docs, history=(), documents=''):
    sources = '\n\n'.join(f'[{n}] {engine.source_text(doc, d["ids"])}' for n, (doc, d) in enumerate(docs.items(), 1))
    user = f'المواد:\n{sources}\n\n'
    if documents:
        user += f'وثائق المستخدم (للوقائع فقط):\n{documents[:MAX_DOCUMENT_CHARS]}\n\n'
    user += f'السؤال: {question}'
    if is_english(question):
        user += '\n\nAnswer in English. Keep the law names and article titles in Arabic exactly as written in the sources.'
    return [{'role': 'system', 'content': SYSTEM}, *history, {'role': 'user', 'content': user}]


# greetings and thanks: a short reply, no law search ("السلام" would otherwise match "السلامة" articles)
GREETING_WORDS = {
    'السلام', 'عليكم', 'ورحمه', 'الله', 'وبركاته', 'سلام', 'مرحبا', 'مرحبتين', 'اهلا', 'هلا', 'صباح', 'مساء',
    'الخير', 'النور', 'هاي', 'كيف', 'حالك', 'الحال', 'شلونك', 'شكرا', 'جزيلا', 'مشكور', 'يعطيك', 'العافيه',
    'جزاك', 'خيرا', 'تسلم', 'يا', 'معين', 'تمام', 'اوكي', 'طيب', 'والله',
    'hi', 'hello', 'hey', 'thanks', 'thank', 'you', 'good', 'morning', 'evening', 'salam', 'ok',
}
THANKS_WORDS = {'شكرا', 'مشكور', 'يعطيك', 'جزاك', 'تسلم', 'thanks', 'thank'}


def small_talk(question):
    """For a message that is only a greeting or thanks: a fixed reply, used if the model can't answer.
    None for anything else."""
    words = re.sub(r'[^\w\s]', ' ', normalize(question).lower()).split()
    if not words or len(words) > 6 or any(w not in GREETING_WORDS for w in words):
        return None
    english = all(re.fullmatch(r'[a-z]+', w) for w in words)
    if any(w in THANKS_WORDS for w in words):
        return "You're welcome! Ask me any time about Saudi laws." if english else 'العفو! أنا هنا متى احتجت، اسألني عن أي نظام أو مادة.'
    if english:
        return "Hello! I'm Mu'een, your assistant for Saudi laws. Ask me about any law, article or legal procedure."
    start = 'وعليكم السلام ورحمة الله! ' if {'السلام', 'سلام'} & set(words) else 'أهلًا بك! '
    return start + 'أنا معين، مساعدك في الأنظمة السعودية. اسألني عن أي نظام أو مادة أو إجراء، مثل: ما مدة الاعتراض بالاستئناف؟'


def chat_reply(question, generate, history=(), fallback=None, system=CHAT_PROMPT):
    """Greetings, thanks, small talk, other topics: the model answers as Mu'een, with no sources."""
    system = system + ('\n- The user wrote in English: reply in English.' if is_english(question) else '')
    try:
        reply = generate([{'role': 'system', 'content': system}, *list(history)[-4:],
                          {'role': 'user', 'content': question}], 300).strip()
    except Exception:
        reply = ''
    reply = reply or fallback or 'أنا معين، مساعدك في الأنظمة السعودية. اسألني عن أي نظام أو مادة أو إجراء.'
    return {'answer': reply, 'sources': [], 'warnings': [], 'rewrites': [], 'not_found': False}


def answer(engine, question, generate, history=(), documents='', rewrite=True):
    """The whole step for already-masked text. generate(messages, max_tokens) -> text."""
    greeting = None if documents else small_talk(question)
    if greeting:
        return chat_reply(question, generate, history, fallback=greeting)
    last_question = next((m['content'] for m in reversed(history) if m['role'] == 'user'), '')
    follow_up = bool(len(question) < 40 and last_question)
    search_text = f'{last_question} {question}'.strip() if follow_up else question
    if documents:                       # "what does the attached file say about…": search the file's text too
        search_text = f'{search_text}\n{documents[:DOCUMENT_SEARCH_CHARS]}'
    rewrites = ()
    if rewrite:
        # the model sees the previous question too, so "explain more" stays a legal follow-up
        asked = f'السؤال السابق: {last_question}\nالرسالة الحالية: {question}' if follow_up and not documents else search_text
        rewrites = rewrite_query(asked, generate)
        if rewrites is None and documents:
            rewrites = ()               # an attached file is always worth reading against the laws
        elif rewrites is None:          # not a legal question: a conversational reply, no search
            return chat_reply(question, generate, history)
        if rewrites and is_english(question):
            # an English question: the laws are Arabic, so the model's Arabic queries lead the search
            search_text = '\n'.join(rewrites) + (f'\n{documents[:DOCUMENT_SEARCH_CHARS]}' if documents else '')
    docs = engine.retrieve(search_text, rewrites)
    reply = generate(build_messages(engine, question, docs, history, documents), 1500) if docs else NOT_FOUND
    not_found = 'لم أجد نصًا نظاميًا' in reply and len(reply) < 300
    formal = '\n'.join(rewrites) + (f'\n{documents[:DOCUMENT_SEARCH_CHARS]}' if documents else '')
    if not_found and rewrites and formal != search_text:
        # dialect words ("فصلني"، "وش أسوي") can pull in the wrong articles: search again with the formal wording
        again = engine.retrieve(formal, rewrites)
        if again and set(again) != set(docs):
            docs = again
            reply = generate(build_messages(engine, question, docs, history, documents), 1500)
            not_found = 'لم أجد نصًا نظاميًا' in reply and len(reply) < 300
    if not_found and not documents:
        # nothing in the laws: if it wasn't really a legal question, the model replies to it instead
        checked = chat_reply(question, generate, history, fallback=NOT_FOUND, system=CHECK_PROMPT)
        if 'لم أجد نصًا نظاميًا' not in checked['answer']:
            return checked
    return {
        'answer': reply,
        'sources': [] if not_found else engine.sources(docs),   # articles the answer didn't use are not sources
        'warnings': engine.repealed_mentions(f'{question}\n{documents}'),
        'rewrites': list(rewrites),
        'not_found': not_found,
    }
