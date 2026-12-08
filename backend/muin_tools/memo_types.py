"""The memos Muin can write: their parts, the articles that require them, and their deadlines.

Each part is written either by the model ("model") or filled on the lawyer's machine from
the case data ("form"), so names, ID numbers and judgment numbers never reach the model.
"required" parts come from the law; parts marked "practice" are how lawyers usually write it.
Every article listed here is checked by the tests against the official law files.
"""

PROCEDURE = "نظام المرافعات الشرعية"
COMMERCIAL = "نظام المحاكم التجارية"
COMMERCIAL_REG = "اللائحة التنفيذية لنظام المحاكم التجارية"
OBJECTION_REG = "اللائحة التنفيذية لطرق الاعتراض على الأحكام"
CRIMINAL = "نظام الإجراءات الجزائية"


def part(title, writer="model", required=True, words=0, guide="", also=(), law=False):
    """also: other headings a lawyer may use for the same part.
    law: the part argues from the law, so articles are searched for it."""
    return {"title": title, "writer": writer, "required": required, "words": words,
            "guide": guide, "also": list(also), "law": law}


# ---------- parts used by many memos ----------

HEADER = part("رأس المذكرة", writer="form", guide="المحكمة والدائرة ورقم القضية ونوع المذكرة")
PARTIES = part("بيانات الأطراف", writer="form", also=["الأطراف", "أطراف الدعوى"])
JUDGMENT = part("بيانات الحكم المعترض عليه", writer="form",
                also=["بيانات الحكم", "الحكم المعترض عليه", "الحكم محل الاعتراض", "الحكم الملتمس"])
FACTS = part("الوقائع", words=250, also=["ملخص الوقائع", "موجز الوقائع", "وقائع الدعوى"],
             guide="الوقائع بترتيب زمني، بدون حكم قانوني عليها")
REQUESTS = part("الطلبات", words=100, also=["طلبات المعترض", "الطلبات الختامية", "الطلب", "طلباتنا"],
                guide="طلبات محددة ومرقمة، كل طلب في سطر")
SIGNATURE = part("الختام", writer="form", guide="التوقيع وتاريخ الإيداع",
                 also=["التوقيع", "مقدمه", "وتفضلوا بقبول"])


def legal_part(title, also=(), words=600, guide=""):
    return part(title, words=words, also=also, guide=guide, law=True)


# ---------- the memos ----------

MEMO_TYPES = {
    # starting the case
    "statement_of_claim": {
        "name": "صحيفة الدعوى",
        "stage": "بدء الدعوى",
        "filed_by": "المدعي",
        "court": "محكمة الدرجة الأولى",
        "for_court": True,
        "parts": [HEADER, PARTIES,
                  part("موضوع الدعوى", words=40, also=["الموضوع"]),
                  FACTS,
                  legal_part("الأسانيد", also=["الأسانيد النظامية", "السند النظامي", "الأسباب"],
                             guide="كل سند مع رقم مادته، وكيف ينطبق على الوقائع"),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "41"), (COMMERCIAL, "20"), (COMMERCIAL_REG, "76"), (COMMERCIAL_REG, "77")],
        "deadline": None,
        "rejection": "في التجاري لا يجمع بين طلبات لا رابط بينها، وإلا تحكم المحكمة بعدم القبول "
                     "(نظام المحاكم التجارية م20، ولائحته م77)",
        "must_have": {"بيانات الأطراف": "نظام المرافعات الشرعية م41، ونظام المحاكم التجارية م20",
                      "الأسانيد": "نظام المحاكم التجارية م20: تحديد جميع أسانيد الدعوى",
                      "الطلبات": "نظام المحاكم التجارية م20: حصر الطلبات"},
        "attachments": ["الوكالة إذا كان المقدم وكيلاً", "المستندات المؤيدة للدعوى"],
    },
    "defense_memo": {
        "name": "مذكرة جوابية",
        "stage": "أثناء نظر الدعوى",
        "filed_by": "المدعى عليه",
        "court": "محكمة الدرجة الأولى",
        "for_court": True,
        "parts": [HEADER, PARTIES, FACTS,
                  legal_part("الدفوع الشكلية", words=200, also=["الدفع الشكلي", "الدفوع الإجرائية"],
                             guide="بطلان الصحيفة أو عدم الاختصاص المكاني تذكر أولاً قبل أي دفاع، وإلا سقط الحق فيها"),
                  legal_part("الدفوع الموضوعية", also=["الرد على الدعوى", "الدفاع", "أوجه الدفاع"]),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "75"), (PROCEDURE, "76")],
        "deadline": None,
        "rejection": "الدفع ببطلان الصحيفة أو عدم الاختصاص المكاني يسقط إذا لم يبد قبل أي طلب أو دفاع "
                     "(نظام المرافعات الشرعية م75)",
        "attachments": ["الوكالة إذا كان المقدم وكيلاً"],
        "practice": True,
    },
    "rebuttal_memo": {
        "name": "مذكرة رد وتعقيب",
        "stage": "أثناء نظر الدعوى",
        "filed_by": "أي من الخصوم",
        "court": "محكمة الدرجة الأولى",
        "for_court": True,
        "parts": [HEADER, PARTIES,
                  part("ملخص ما قدمه الخصم", words=200, also=["ملخص مذكرة الخصم", "ما ورد في مذكرة الخصم"]),
                  legal_part("الرد", also=["التعقيب", "الرد على ما ورد"]),
                  REQUESTS, SIGNATURE],
        "articles": [],
        "deadline": None,
        "rejection": None,
        "attachments": [],
        "practice": True,
    },
    "incidental_request": {
        "name": "صحيفة طلب عارض",
        "stage": "أثناء نظر الدعوى",
        "filed_by": "المدعي أو المدعى عليه",
        "court": "محكمة الدرجة الأولى",
        "for_court": True,
        "parts": [HEADER, PARTIES,
                  part("الطلب الأصلي", words=80, also=["الدعوى الأصلية"]),
                  legal_part("الطلب العارض ووجه ارتباطه", words=400, also=["الطلب العارض", "وجه الارتباط"],
                             guide="الطلب، ونوعه من الأنواع في النظام، وارتباطه بالطلب الأصلي"),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "82"), (PROCEDURE, "83"), (PROCEDURE, "84"), (COMMERCIAL, "26")],
        "deadline": "قبل إقفال باب المرافعة (نظام المرافعات الشرعية م82)",
        "rejection": "لا تقبل الطلبات العارضة بعد إقفال باب المرافعة (نظام المرافعات الشرعية م82)",
        "attachments": [],
    },
    "intervention": {
        "name": "صحيفة تدخل",
        "stage": "أثناء نظر الدعوى",
        "filed_by": "ذو مصلحة من غير الخصوم",
        "court": "محكمة الدرجة الأولى",
        "for_court": True,
        "parts": [HEADER, PARTIES,
                  legal_part("المصلحة في التدخل", words=300, also=["صفة المتدخل", "مصلحة المتدخل"],
                             guide="هل التدخل انضمام لأحد الخصوم أو طلب الحكم لنفسه، وما مصلحته"),
                  legal_part("الأسانيد", words=400, also=["الأسانيد النظامية"]),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "81")],
        "deadline": "قبل إقفال باب المرافعة (نظام المرافعات الشرعية م81)",
        "rejection": "لا يقبل التدخل بعد إقفال باب المرافعة (نظام المرافعات الشرعية م81)",
        "attachments": [],
    },
    "joinder_request": {
        "name": "طلب إدخال",
        "stage": "أثناء نظر الدعوى",
        "filed_by": "أحد الخصوم",
        "court": "محكمة الدرجة الأولى",
        "for_court": True,
        "parts": [HEADER, PARTIES,
                  part("بيانات المطلوب إدخاله", writer="form", also=["المطلوب إدخاله"]),
                  legal_part("سبب الإدخال", words=350, also=["أسباب الإدخال", "وجه الإدخال"],
                             guide="ما مصلحة العدالة أو إظهار الحقيقة في إدخاله"),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "80")],
        "deadline": None,
        "rejection": None,
        "attachments": [],
    },
    "closing_memo": {
        "name": "مذكرة ختامية",
        "stage": "قبل إقفال باب المرافعة",
        "filed_by": "أي من الخصوم",
        "court": "محكمة الدرجة الأولى",
        "for_court": True,
        "parts": [HEADER, PARTIES, FACTS,
                  legal_part("ملخص الدفوع والأسانيد", words=700, also=["الأسانيد", "خلاصة الدفاع"]),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "69")],
        "deadline": "قبل إقفال باب المرافعة (نظام المرافعات الشرعية م69)",
        "rejection": None,
        "attachments": [],
        "practice": True,
    },
    "interpretation_request": {
        "name": "صحيفة طلب تفسير حكم",
        "stage": "بعد الحكم",
        "filed_by": "أي من الخصوم",
        "court": "المحكمة التي أصدرت الحكم",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT,
                  part("موضع الغموض في المنطوق", words=250, also=["الغموض", "اللبس"],
                       guide="النص الغامض من منطوق الحكم كما هو، ووجه الغموض"),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "173")],
        "deadline": None,
        "rejection": None,
        "must_have": {"بيانات الحكم المعترض عليه": "نظام المرافعات الشرعية م173", "موضع الغموض في المنطوق": "نظام المرافعات الشرعية م173"},
        "attachments": ["صورة صك الحكم"],
    },

    # objecting to judgments
    "appeal": {
        "name": "مذكرة اعتراض بطلب الاستئناف",
        "stage": "الاعتراض على حكم الدرجة الأولى",
        "filed_by": "المحكوم عليه",
        "court": "تودع لدى المحكمة التي أصدرت الحكم",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT, FACTS,
                  legal_part("أسباب الاعتراض", words=800, also=["الأسباب", "أوجه الاعتراض", "أسباب الاستئناف"],
                             guide="كل سبب في فقرة: ما أخطأ فيه الحكم، والمادة، وأثره على النتيجة"),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "185"), (PROCEDURE, "186"), (PROCEDURE, "187"), (PROCEDURE, "188"),
                     (COMMERCIAL, "79"), (COMMERCIAL, "81"), (OBJECTION_REG, "10")],
        "deadline": {"court": "general", "commercial_court": "commercial"},
        "rejection": "بدون أسباب وطلبات تحكم المحكمة من تلقاء نفسها بعدم القبول (لائحة طرق الاعتراض م10). "
                     "ولا تقبل طلبات جديدة في الاستئناف (نظام المرافعات الشرعية م186)",
        "must_have": {"بيانات الحكم المعترض عليه": "نظام المرافعات الشرعية م188",
                      "أسباب الاعتراض": "عدم القبول، لائحة طرق الاعتراض م10، ونظام المرافعات الشرعية م188",
                      "الطلبات": "عدم القبول، لائحة طرق الاعتراض م10، ونظام المرافعات الشرعية م188",
                      "الختام": "التوقيع وتاريخ الإيداع، نظام المرافعات الشرعية م188"},
        "attachments": ["الوثيقة التي تثبت صفة ممثل المعترض إن وجد (لائحة طرق الاعتراض م10)"],
    },
    "appeal_reply": {
        "name": "مذكرة رد على الاعتراض بالاستئناف",
        "stage": "الاستئناف",
        "filed_by": "المستأنف ضده",
        "court": "محكمة الاستئناف",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT,
                  part("ملخص أسباب الاعتراض", words=200, also=["ملخص الاعتراض", "ما ورد في الاعتراض"]),
                  legal_part("الرد على أسباب الاعتراض", also=["الرد", "الرد على الاعتراض"]),
                  REQUESTS, SIGNATURE],
        "articles": [(OBJECTION_REG, "26")],
        "deadline": "قبل الجلسة الأولى إذا كان الاستئناف مرافعة (لائحة طرق الاعتراض م26)",
        "rejection": None,
        "attachments": [],
    },
    "cassation": {
        "name": "مذكرة اعتراض بطلب النقض",
        "stage": "الاعتراض على حكم الاستئناف",
        "filed_by": "المحكوم عليه",
        "court": "تودع لدى محكمة الاستئناف التي أصدرت الحكم أو أيدته",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT, FACTS,
                  legal_part("أسباب الاعتراض", words=900, also=["الأسباب", "أوجه الاعتراض", "أسباب النقض"],
                             guide="لكل سبب: أي حالة من حالات النقض، وموضعه من الحكم، ووجه المخالفة، وأثرها، "
                                   "وهل أبدي في الاستئناف أو لماذا لم يمكن إبداؤه. لا تحل إلى مذكرة الاستئناف"),
                  part("طلب وقف التنفيذ", required=False, words=120, also=["وقف التنفيذ"],
                       guide="فقط إذا كان التنفيذ يخشى منه ضرر جسيم يتعذر تداركه"),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "193"), (PROCEDURE, "194"), (PROCEDURE, "195"), (PROCEDURE, "196"),
                     (PROCEDURE, "199"), (COMMERCIAL, "88"), (COMMERCIAL, "89"), (OBJECTION_REG, "42")],
        "deadline": {"court": "cassation"},
        "rejection": "إذا لم تحدد الأسباب وموضعها ووجه المخالفة وأثرها حكمت المحكمة بعدم القبول، والإحالة إلى "
                     "أسباب مذكرة الاستئناف تجعل المذكرة خالية من الأسباب (لائحة طرق الاعتراض م42). "
                     "ولا يتمسك بسبب لم يرد في المذكرة (نظام المرافعات الشرعية م199)",
        "must_have": {"بيانات الأطراف": "نظام المرافعات الشرعية م195", "بيانات الحكم المعترض عليه": "نظام المرافعات الشرعية م195", "أسباب الاعتراض": "عدم القبول، لائحة طرق الاعتراض م42، ونظام المرافعات الشرعية م195", "الطلبات": "نظام المرافعات الشرعية م195", "الختام": "التوقيع وتاريخ الإيداع، نظام المرافعات الشرعية م195"},
        "attachments": [],
    },
    "cassation_reply": {
        "name": "مذكرة رد على الاعتراض بطلب النقض",
        "stage": "النقض",
        "filed_by": "المعترض ضده",
        "court": "المحكمة العليا",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT,
                  part("ملخص أسباب الاعتراض", words=200, also=["ملخص الاعتراض"]),
                  legal_part("الرد على أسباب الاعتراض", also=["الرد"]),
                  REQUESTS, SIGNATURE],
        "articles": [(OBJECTION_REG, "43")],
        "deadline": {"court": "cassation_reply"},
        "rejection": None,
        "attachments": [],
    },
    "review_petition": {
        "name": "صحيفة التماس إعادة النظر",
        "stage": "بعد الحكم النهائي",
        "filed_by": "أي من الخصوم",
        "court": "المحكمة التي أصدرت الحكم",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT,
                  part("ملخص الحكم", words=200, also=["موجز الحكم"]),
                  legal_part("أسباب الالتماس", words=700, also=["الأسباب", "حالة الالتماس"],
                             guide="أي حالة من حالات الالتماس، والوقائع التي تثبتها، ومتى علم بها، وأثرها في الحكم"),
                  REQUESTS, SIGNATURE],
        "articles": [(PROCEDURE, "200"), (PROCEDURE, "201"), (PROCEDURE, "202"), (OBJECTION_REG, "51"),
                     (COMMERCIAL, "86"), (COMMERCIAL, "87")],
        "deadline": {"court": "review"},
        "rejection": "يجب أن ترافق الصحيفة ما يثبت الحالة، مثل ما يثبت التزوير أو تعذر إبراز الأوراق (لائحة طرق الاعتراض م51)",
        "must_have": {"بيانات الحكم المعترض عليه": "نظام المرافعات الشرعية م202", "أسباب الالتماس": "نظام المرافعات الشرعية م202، ولائحة طرق الاعتراض م51"},
        "attachments": ["ما يثبت حالة الالتماس (لائحة طرق الاعتراض م51)"],
    },

    # criminal cases
    "criminal_appeal": {
        "name": "مذكرة اعتراض بطلب الاستئناف (جزائي)",
        "stage": "الاعتراض على حكم جزائي",
        "filed_by": "المحكوم عليه أو المدعي العام أو المدعي بالحق الخاص",
        "court": "تودع لدى المحكمة التي أصدرت الحكم",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT, FACTS,
                  legal_part("أسباب الاعتراض", words=800, also=["الأسباب", "أوجه الاعتراض"]),
                  REQUESTS, SIGNATURE],
        "articles": [(CRIMINAL, "194"), (CRIMINAL, "195")],
        "deadline": {"court": "criminal"},
        "rejection": None,
        "must_have": {"بيانات الحكم المعترض عليه": "نظام الإجراءات الجزائية م195", "أسباب الاعتراض": "نظام الإجراءات الجزائية م195", "الطلبات": "نظام الإجراءات الجزائية م195", "الختام": "التوقيع وتاريخ الإيداع، نظام الإجراءات الجزائية م195"},
        "attachments": [],
    },
    "criminal_cassation": {
        "name": "مذكرة اعتراض بطلب النقض (جزائي)",
        "stage": "الاعتراض على حكم استئناف جزائي",
        "filed_by": "المحكوم عليه أو المدعي العام أو المدعي بالحق الخاص",
        "court": "تودع لدى محكمة الاستئناف",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT, FACTS,
                  legal_part("أسباب الاعتراض", words=900, also=["الأسباب", "أسباب النقض"]),
                  REQUESTS, SIGNATURE],
        "articles": [(CRIMINAL, "198"), (CRIMINAL, "199"), (CRIMINAL, "200"), (CRIMINAL, "203")],
        "deadline": {"court": "criminal_cassation"},
        "rejection": "لا يتمسك أمام المحكمة العليا بسبب لم يرد في المذكرة (نظام الإجراءات الجزائية م203)",
        "must_have": {"بيانات الأطراف": "نظام الإجراءات الجزائية م200", "بيانات الحكم المعترض عليه": "نظام الإجراءات الجزائية م200", "أسباب الاعتراض": "نظام الإجراءات الجزائية م200", "الطلبات": "نظام الإجراءات الجزائية م200", "الختام": "التوقيع وتاريخ الإيداع، نظام الإجراءات الجزائية م200"},
        "attachments": [],
    },
    "criminal_review": {
        "name": "صحيفة طلب إعادة النظر (جزائي)",
        "stage": "بعد الحكم النهائي بالعقوبة",
        "filed_by": "أي من الخصوم",
        "court": "المحكمة التي أصدرت الحكم",
        "for_court": True,
        "parts": [HEADER, PARTIES, JUDGMENT,
                  legal_part("أسباب الطلب", words=700, also=["الأسباب"]),
                  REQUESTS, SIGNATURE],
        "articles": [(CRIMINAL, "204"), (CRIMINAL, "205"), (CRIMINAL, "208")],
        "deadline": None,
        "rejection": "لا يجدد الطلب إذا رفض بناء على الوقائع نفسها (نظام الإجراءات الجزائية م208)",
        "must_have": {"بيانات الحكم المعترض عليه": "نظام الإجراءات الجزائية م205", "أسباب الطلب": "نظام الإجراءات الجزائية م205"},
        "attachments": [],
    },

    # not filed with a court
    "legal_opinion": {
        "name": "مذكرة رأي قانوني",
        "stage": "استشارة",
        "filed_by": "المحامي لموكله",
        "court": None,
        "for_court": False,
        "parts": [HEADER,
                  part("المسألة", words=120, also=["السؤال", "موضوع الاستشارة"]),
                  FACTS,
                  legal_part("النصوص المنطبقة", words=400, also=["الأنظمة المنطبقة", "السند النظامي"]),
                  legal_part("التحليل", words=600, also=["الرأي"]),
                  part("الخلاصة", words=150, also=["النتيجة", "التوصية"]),
                  SIGNATURE],
        "articles": [],
        "deadline": None,
        "rejection": None,
        "attachments": [],
        "practice": True,
    },
    "legal_notice": {
        "name": "إنذار",
        "stage": "قبل الدعوى",
        "filed_by": "صاحب الحق أو وكيله",
        "court": None,
        "for_court": False,
        "parts": [HEADER, PARTIES,
                  part("الموضوع", words=150, also=["موضوع الإنذار"]),
                  legal_part("السند", words=250, also=["الأسانيد"]),
                  part("المطلوب والمهلة", words=120, also=["المطلوب", "المهلة"],
                       guide="ما يجب على المنذر فعله، والمهلة، وما سيتخذ بعدها"),
                  SIGNATURE],
        "articles": [],
        "deadline": None,
        "rejection": None,
        "attachments": [],
        "practice": True,
    },
}


def get_memo_type(key):
    if key not in MEMO_TYPES:
        raise ValueError(f"unknown memo type: {key}. Known: {', '.join(MEMO_TYPES)}")
    return MEMO_TYPES[key]


def model_parts(memo_type):
    return [p for p in memo_type["parts"] if p["writer"] == "model"]
