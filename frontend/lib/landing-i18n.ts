/**
 * Text for the marketing landing page (the app's own text stays in i18n.ts).
 * Article texts are quoted from the Bureau of Experts (laws.boe.gov.sa):
 *  - Labor Law, Article 77 (current wording)
 *  - Law of Sharia Procedure, Articles 187 and 188
 */
export const BOE_LABOR = "https://laws.boe.gov.sa/boelaws/laws/lawdetails/08381293-6388-48e2-8ad2-a9a700f2aa94/1";
export const BOE_PROCEDURE = "https://laws.boe.gov.sa/BoeLaws/Laws/LawDetails/f0eaae46-9f84-40ee-815e-a9a700f268b3/1";

export type Status = "ok" | "amended" | "repealed";
export interface DemoSource { n: number; law: string; art: string; status: Status; text: string; url: string; from?: string }
/**
 * answer blocks: a paragraph (optionally labelled, like the notebook's المصدر / النص / الحكم / الاستثناءات),
 * or a list; "[n]" inside text becomes a citation chip
 */
export type Block = { k?: string; p: string } | { li: string[] };
export interface Scenario { tab: string; q: string; trace: string; answer: Block[]; sources: DemoSource[] }

const AR_77 =
  "ما لم يتضمن العقد تعويضًا محددًا مقابل إنهائه من أحد الطرفين لسبب غير مشروع، يستحق الطرف المتضرر من إنهاء العقد تعويضًا على النحو الآتي: ١- أجر خمسة عشر يومًا عن كل سنة من سنوات خدمة العامل، إذا كان العقد غير محدد المدة. ٢- أجر المدة الباقية من العقد إذا كان العقد محدد المدة. ٣- يجب ألا يقل التعويض المشار إليه في الفقرتين (١) و(٢) من هذه المادة عن أجر العامل لمدة شهرين.";
const AR_187 =
  "مدة الاعتراض بطلب الاستئناف أو التدقيق ثلاثون يومًا، ويستثنى من ذلك الأحكام الصادرة في المسائل المستعجلة فتكون عشرة أيام. فإذا لم يقدم المعترض اعتراضه خلال هاتين المدتين سقط حقه في طلب الاستئناف أو التدقيق…";
const AR_188 =
  "يحصل الاعتراض بطلب الاستئناف أو التدقيق، بمذكرة تودع لدى إدارة المحكمة التي أصدرت الحكم، مشتملة على بيان الحكم المعترض عليه، ورقمه، وتاريخه، والأسباب التي بُني عليها الاعتراض، وطلبات المعترض، وتوقيعه، وتاريخ إيداع مذكرة الاعتراض…";

export const LANDING = {
  ar: {
    brand: "معين",
    navDemo: "جرّبه",
    navJourney: "طريقة العمل",
    navMap: "ماذا يقرأ",
    navMemo: "مراجعة المذكرات",
    navLimits: "حدوده",
    start: "جرّب معين",
    titleA: "كل جواب،",
    titleB: "ومعه",
    titleMark: "مادته.",
    sub: "اسأل بلغتك عن الأنظمة السعودية. يبحث معين في المواد، ويكتب لك جوابًا واضحًا، ويضع بجانب كل جملة المادة التي جاءت منها، ورابط نصها الرسمي، وحالتها إن كانت معدّلة أو ملغاة.",
    heroAside: "ورابط نصّها الرسمي",
    demoHint: "اضغط أي رقم وتقرأ المادة",
    endHint: "ابدأ من هنا",
    memoScrawl: "قبل التعديل!",
    ctaAsk: "اسأل سؤالك الأول",
    ctaWatch: "طريقة العمل",
    // live demo
    demoNew: "محادثة جديدة",
    demoCases: "القضايا",
    demoCase1: "قضية عمالية",
    demoCase2: "اعتراض على حكم",
    demoAskPh: "اسأل معين…",
    demoOpen: "فتح النص الرسمي",
    replay: "إعادة",
    liveTab: "سؤالك",
    livePh: "اكتب سؤالك هنا…",
    liveError: "تعذّر الوصول إلى خادم معين. حاول مرة أخرى بعد قليل.",
    traceLive: (n: number) => (n === 1 ? "وجدتُ مادة واحدة" : n === 2 ? "وجدتُ مادتين" : n <= 10 ? `وجدتُ ${n} مواد` : `وجدتُ ${n} مادة`),
    stages: ["أفهم السؤال وأعيد صياغته", "أبحث في الأنظمة السعودية", "أرتّب المواد الأقرب", "أكتب الجواب من المواد"],
    st: { ok: "سارية", amended: "معدّلة", repealed: "ملغاة" } as Record<Status, string>,
    scenarios: [
      {
        tab: "عمالي",
        q: "ما التعويض إذا أنهى صاحب العمل العقد لسبب غير مشروع؟",
        trace: "بحثتُ في 14 مادة · صياغتان",
        answer: [
          { k: "المصدر", p: "نظام العمل - المادة السابعة والسبعون [1]" },
          { k: "النص", p: "«يستحق الطرف المتضرر من إنهاء العقد تعويضًا على النحو الآتي: أجر خمسة عشر يومًا عن كل سنة من سنوات خدمة العامل، إذا كان العقد غير محدد المدة»" },
          { k: "الحكم", p: "يستحق العامل أجر خمسة عشر يومًا عن كل سنة خدمة في العقد غير محدد المدة، أو أجر المدة الباقية في العقد محدد المدة، ولا يقل التعويض في الحالتين عن أجر شهرين [1]." },
          { k: "الاستثناءات", p: "إذا تضمّن العقد تعويضًا محددًا مقابل الإنهاء، فيُعمل بما في العقد." },
        ],
        sources: [{ n: 1, law: "نظام العمل", art: "المادة السابعة والسبعون", status: "amended", text: AR_77, url: BOE_LABOR }],
      },
      {
        tab: "مرافعات",
        q: "كم مدة الاعتراض بالاستئناف على الحكم؟",
        trace: "بحثتُ في 11 مادة · صياغة واحدة",
        answer: [
          { k: "المصدر", p: "نظام المرافعات الشرعية - المادة السابعة والثمانون بعد المائة [1]" },
          { k: "النص", p: "«مدة الاعتراض بطلب الاستئناف أو التدقيق ثلاثون يومًا، ويستثنى من ذلك الأحكام الصادرة في المسائل المستعجلة فتكون عشرة أيام»" },
          { k: "الحكم", p: "لك ثلاثون يومًا للاعتراض، وإذا لم تعترض خلالها سقط حقك في طلب الاستئناف أو التدقيق. ويُقدَّم الاعتراض بمذكرة تودع لدى إدارة المحكمة التي أصدرت الحكم [2]." },
          { k: "الاستثناءات", p: "الأحكام الصادرة في المسائل المستعجلة: عشرة أيام." },
        ],
        sources: [
          { n: 1, law: "نظام المرافعات الشرعية", art: "المادة السابعة والثمانون بعد المائة", status: "ok", text: AR_187, url: BOE_PROCEDURE },
          { n: 2, law: "نظام المرافعات الشرعية", art: "المادة الثامنة والثمانون بعد المائة", status: "ok", text: AR_188, url: BOE_PROCEDURE },
        ],
      },
    ] as Scenario[],
    // numbers (from the team notebook's run)
    statsTitle: "ما وراء كل جواب، بالأرقام",
    st1: "مادة نظامية من هيئة الخبراء ووزارة العدل",
    st1n: (c: string) => `مقسّمة إلى ${c} مقطعًا للبحث`,
    st2: "من أسئلة الاختبار ظهرت مادتها الصحيحة ضمن أول خمس نتائج",
    st2n: (n: number) => `على ${n} سؤالًا`,
    st3: "مادة ملغاة تُستبعد من الأجوبة، ويُنبَّه إليها في المذكرات",
    st3n: "لا يُبنى عليها جواب",
    st4: "من الأسئلة خارج الأنظمة رفض معين الإجابة عنها بدل أن يخمّن",
    st4n: (n: number) => `من ${n} سؤالًا`,
    statsFoot: (n: number, cited: number) =>
      `من تقييم الفريق على ${n} سؤالًا (66 من وزارة العدل و84 من هيئة الخبراء). هذه أرقام البحث؛ أما المادة التي يذكرها الجواب في «المصدر» فكانت الصحيحة في ${cited}% من الأسئلة، ومراجعة صحة الأجوبة يدويًا ما زالت جارية.`,
    // before / after
    baTitle: "النظام كاملًا، أو المادة التي تحتاجها",
    baSub: "اسحب الخط لترى الفرق",
    baDoc: "نظام العمل",
    baBefore: "تبحث بنفسك",
    baAfter: "تسأل معين",
    baDrag: "اسحب",
    // law map
    mapTitle: "ماذا يقرأ معين",
    mapSub: "كل نجمة نظام أو لائحة، وكل مجموعة باب من أبواب الأنظمة. مرّر المؤشر على نجمة لترى اسمها.",
    mapNoteTest: (laws: number, q: number) => `العيّنة: ${laws} نظامًا ولائحة وردت في أسئلة الاختبار الـ${q}، من أصل أكثر من عشرين ألف مادة.`,
    mapNoteCorpus: (laws: number) => `${laws} نظامًا ولائحة، وحجم النجمة بعدد موادها.`,
    mapCount: (n: number) => `${n} ${n === 1 ? "سؤال" : "أسئلة"} في الاختبار`,
    mapCountCorpus: (n: number) => `${n} مادة`,
    cats: { courts: "القضاء والإجراءات", commerce: "التجارة والمال", realestate: "العقار", criminal: "الجزائي والأمن", family: "الأسرة والرعاية", bodies: "الأجهزة الحكومية", other: "أنظمة أخرى" } as Record<string, string>,
    // journey
    jTitle: "من سؤالك إلى المادة",
    chapters: [
      { t: "تكتب بلغتك", d: "لا تحتاج أن تعرف رقم المادة أو اسم النظام. يعيد معين صياغة سؤالك بالمصطلحات النظامية ليصل إلى المواد الصحيحة." },
      { t: "يبحث في المواد", d: "يبحث في أكثر من عشرين ألف مادة بالمعنى وبالكلمات معًا، ويلتقط ما يتصل بسؤالك فعلًا، لا ما يشبهه في الكلمات فقط." },
      { t: "يرتّب الأقرب", d: "يعطي كل مادة درجة صلة، ويقدّم الأقرب. ترى هذه الدرجة بنفسك في كل مصدر." },
      { t: "يكتب من المواد فقط", d: "الجواب مبني على المواد التي وجدها، وكل جملة تحمل رقم مصدرها. إن لم يجد نصًا، يقول لك ذلك." },
    ],
    jQ: "صاحب العمل فصلني بدون سبب، وش حقي؟",
    jRewrites: ["إنهاء عقد العمل لسبب غير مشروع", "التعويض عن الفصل من العمل"],
    jAnswer: "يستحق العامل تعويضًا: أجر خمسة عشر يومًا عن كل سنة خدمة في العقد غير محدد المدة، ولا يقل عن أجر شهرين",
    jStep: "الخطوة",
    // memo
    mTitle: "قبل أن تقدّم مذكرتك، دع معين يقرأها",
    mSub: "ارفع المذكرة، فيتتبّع معين كل مادة استشهدت بها، ويقارنها بنصها الحالي، وينبّهك إلى ما عُدّل أو أُلغي قبل أن تراه المحكمة.",
    mPoints: ["يقرأ PDF وWord والصور", "يطابق كل استشهاد بنصه الحالي", "يكتب لك تنبيهًا واضحًا بجانب السطر"],
    paperTitle: "مذكرة اعتراض",
    paperTo: "أصحاب الفضيلة قضاة الدائرة المختصة",
    paperGreeting: "السلام عليكم ورحمة الله وبركاته،",
    paperL1: "نتقدّم بهذه المذكرة اعتراضًا على الحكم الصادر في القضية المشار إليها، وذلك خلال المدة النظامية المنصوص عليها في المادة (187) من نظام المرافعات الشرعية.",
    paperL2: "وحيث إن المدعى عليها أنهت عقد موكّلنا دون سبب مشروع، فإنه يستحق تعويضًا تقدّره هيئة تسوية الخلافات العمالية وفقًا للمادة (77) من نظام العمل،",
    paperL3: "ويطلب موكّلنا الحكم له بالتعويض، وما يستحقه من أجر وبدلات.",
    noteOk: "المادة (187) سارية · المدة ثلاثون يومًا",
    noteWarn: "المادة (77) معدّلة: النص الحالي يحدد التعويض بأجر 15 يومًا عن كل سنة، ولا يقل عن أجر شهرين",
    scanning: "يراجع الاستشهادات…",
    // limits
    lTitle: "ما يفعله معين، وما لا يفعله",
    limits: [
      { t: "يجيب من النصوص", d: "كل جواب مبني على مواد منشورة، وتستطيع فتح كل مادة والتحقق منها بنفسك." },
      { t: "يقول «لم أجد»", d: "إذا لم يجد نصًا نظاميًا يجيب سؤالك، يخبرك بذلك بدل أن يخمّن." },
      { t: "لا يغني عن المحامي", d: "معين يختصر عليك البحث، لكن القرار في قضيتك يحتاج محاميًا مرخّصًا." },
    ],
    notFound: "لم أجد نصًا نظاميًا يجيب عن هذا السؤال.",
    notFoundHint: "جرّب صياغة أخرى أو اذكر اسم النظام.",
    // closing
    endTitle: "اسأل. واقرأ المادة بنفسك.",
    footNote: "معين أداة مساعدة، ولا يغني عن استشارة محامٍ مرخّص.",
    rights: "جميع الحقوق محفوظة",
  },
  en: {
    brand: "Mu'een",
    navDemo: "Try it",
    navJourney: "How it works",
    navMap: "What it reads",
    navMemo: "Memo review",
    navLimits: "Limits",
    start: "Try Mu'een",
    titleA: "Every answer,",
    titleB: "with its",
    titleMark: "article.",
    sub: "Ask about Saudi laws in your own words. Mu'een searches the articles, writes a clear answer, and puts the source article next to every sentence, with a link to its official text and whether it was amended or repealed.",
    heroAside: "and a link to the official text",
    demoHint: "tap any number to read the article",
    endHint: "start here",
    memoScrawl: "old wording!",
    ctaAsk: "Ask your first question",
    ctaWatch: "How it works",
    demoNew: "New chat",
    demoCases: "Cases",
    demoCase1: "Labor case",
    demoCase2: "Appeal",
    demoAskPh: "Ask Mu'een…",
    demoOpen: "Open official text",
    replay: "Replay",
    liveTab: "Your question",
    livePh: "Type your question…",
    liveError: "Couldn't reach the Mu'een server. Please try again shortly.",
    traceLive: (n: number) => `Found ${n} ${n === 1 ? "article" : "articles"}`,
    stages: ["Understanding and rephrasing", "Searching Saudi laws", "Ranking the closest articles", "Writing from the articles"],
    st: { ok: "In force", amended: "Amended", repealed: "Repealed" } as Record<Status, string>,
    scenarios: [
      {
        tab: "Labor",
        q: "What compensation applies if the employer ends the contract without a valid reason?",
        trace: "Searched 14 articles · 2 rewrites",
        answer: [
          { k: "Source", p: "Labor Law - Article 77 [1]" },
          { k: "Text", p: "\u201cThe party harmed by the termination is owed compensation as follows: 15 days' wage for each year of the worker's service, if the contract has no fixed term.\u201d" },
          { k: "Ruling", p: "The worker is owed 15 days' wage per year of service on an open-ended contract, or the wage for the rest of a fixed-term contract, and in both cases not less than two months' wage [1]." },
          { k: "Exceptions", p: "If the contract sets a specific amount for termination, the contract applies." },
        ],
        sources: [{ n: 1, law: "Labor Law", art: "Article 77", status: "amended", text: AR_77, url: BOE_LABOR }],
      },
      {
        tab: "Procedure",
        q: "How long do I have to appeal a judgment?",
        trace: "Searched 11 articles · 1 rewrite",
        answer: [
          { k: "Source", p: "Law of Sharia Procedure - Article 187 [1]" },
          { k: "Text", p: "\u201cThe period to object by appeal or review is thirty days, except judgments in urgent matters, which is ten days.\u201d" },
          { k: "Ruling", p: "You have thirty days to object; after that the right to appeal or review lapses. The objection is filed as a memo with the court that issued the judgment [2]." },
          { k: "Exceptions", p: "Judgments in urgent matters: ten days." },
        ],
        sources: [
          { n: 1, law: "Law of Sharia Procedure", art: "Article 187", status: "ok", text: AR_187, url: BOE_PROCEDURE },
          { n: 2, law: "Law of Sharia Procedure", art: "Article 188", status: "ok", text: AR_188, url: BOE_PROCEDURE },
        ],
      },
    ] as Scenario[],
    statsTitle: "Behind every answer, in numbers",
    st1: "articles from the Bureau of Experts and the Ministry of Justice",
    st1n: (c: string) => `split into ${c} searchable passages`,
    st2: "of test questions had the right article in the top five results",
    st2n: (n: number) => `on ${n} questions`,
    st3: "repealed articles kept out of answers and flagged in memos",
    st3n: "never used to answer",
    st4: "of out-of-scope questions were refused instead of guessed",
    st4n: (n: number) => `of ${n} questions`,
    statsFoot: (n: number, cited: number) =>
      `From the team's evaluation on ${n} questions (66 from the Ministry of Justice, 84 from the Bureau of Experts). These measure search; the article named in the answer's "Source" line was the right one in ${cited}% of questions, and a manual review of answer correctness is still in progress.`,
    baTitle: "The whole law, or the one article you need",
    baSub: "Drag the line to see the difference",
    baDoc: "Labor Law",
    baBefore: "Searching yourself",
    baAfter: "Asking Mu'een",
    baDrag: "drag",
    mapTitle: "What Mu'een reads",
    mapSub: "Each star is a law or regulation, each cluster a branch of law. Hover a star to see its name.",
    mapNoteTest: (laws: number, q: number) => `Sample: the ${laws} laws and regulations named in the ${q} test questions, out of more than twenty thousand articles.`,
    mapNoteCorpus: (laws: number) => `${laws} laws and regulations, each star sized by its number of articles.`,
    mapCount: (n: number) => `${n} test ${n === 1 ? "question" : "questions"}`,
    mapCountCorpus: (n: number) => `${n} articles`,
    cats: { courts: "Courts and procedure", commerce: "Commerce and finance", realestate: "Real estate", criminal: "Criminal and security", family: "Family and welfare", bodies: "Government bodies", other: "Other laws" } as Record<string, string>,
    jTitle: "From your question to the article",
    chapters: [
      { t: "You ask in your words", d: "You don't need the article number or the law's name. Mu'een rephrases your question in legal terms to reach the right articles." },
      { t: "It searches the articles", d: "It searches more than twenty thousand articles by meaning and by keyword together, and picks the ones that truly relate to your question, not just ones with similar words." },
      { t: "It ranks the closest", d: "Each article gets a relevance score and the closest come first. You can see that score on every source." },
      { t: "It writes only from them", d: "The answer is built on the articles it found, and every sentence carries its source number. If it finds no text, it says so." },
    ],
    jQ: "My employer fired me for no reason. What am I owed?",
    jRewrites: ["Termination of a labor contract without a valid reason", "Compensation for dismissal"],
    jAnswer: "The worker is owed 15 days' wage for each year of service on an open-ended contract, and not less than two months' wage",
    jStep: "Step",
    mTitle: "Before you file your memo, let Mu'een read it",
    mSub: "Upload the memo. Mu'een traces every article you cited, compares it with its current text, and flags what was amended or repealed before the court sees it.",
    mPoints: ["Reads PDF, Word and images", "Checks each citation against its current text", "Writes a clear note next to the line"],
    paperTitle: "Objection memo",
    paperTo: "To the judges of the competent circuit",
    paperGreeting: "Peace be upon you,",
    paperL1: "We submit this memo objecting to the judgment issued in the above case, within the period set by Article (187) of the Law of Sharia Procedure.",
    paperL2: "Whereas the defendant ended our client's contract without a valid reason, he is owed compensation to be assessed by the labor disputes commission under Article (77) of the Labor Law,",
    paperL3: "Our client asks to be awarded compensation and any wages and allowances due.",
    noteOk: "Article 187 in force · thirty days",
    noteWarn: "Article 77 was amended: it now sets 15 days' wage per year of service, at least two months' wage",
    scanning: "Checking citations…",
    lTitle: "What Mu'een does, and what it doesn't",
    limits: [
      { t: "Answers from the texts", d: "Every answer is built on published articles, and you can open each one and check it yourself." },
      { t: "Says \"I couldn't find it\"", d: "If no legal text answers your question, it tells you instead of guessing." },
      { t: "Doesn't replace a lawyer", d: "Mu'een saves you the search, but decisions in your case need a licensed lawyer." },
    ],
    notFound: "I couldn't find a legal text that answers this question.",
    notFoundHint: "Try other wording or name the law.",
    endTitle: "Ask. Then read the article yourself.",
    footNote: "Mu'een is an assistant tool and does not replace advice from a licensed lawyer.",
    rights: "All rights reserved",
  },
};

export type LT = (typeof LANDING)["ar"];

/** article tiles for the scroll story (labels only) */
export const TILES: { law: { ar: string; en: string }; art: number; match?: number }[] = [
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 74 },
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 75 },
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 76, match: 2 },
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 77, match: 1 },
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 80 },
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 81 },
  { law: { ar: "نظام المرافعات الشرعية", en: "Sharia Procedure" }, art: 185 },
  { law: { ar: "نظام المرافعات الشرعية", en: "Sharia Procedure" }, art: 187 },
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 84 },
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 85, match: 3 },
  { law: { ar: "نظام الإثبات", en: "Law of Evidence" }, art: 53 },
  { law: { ar: "نظام الإثبات", en: "Law of Evidence" }, art: 55 },
  { law: { ar: "نظام المعاملات المدنية", en: "Civil Transactions" }, art: 1 },
  { law: { ar: "نظام العمل", en: "Labor Law" }, art: 55 },
  { law: { ar: "نظام المرافعات الشرعية", en: "Sharia Procedure" }, art: 188 },
];
export const SCORES: Record<number, number> = { 1: 0.94, 2: 0.81, 3: 0.66 };

/** Real Labor Law articles (current wording) for the before / after wall. */
export const LABOR_WALL: { art: string; text: string }[] = [
  { art: "المادة الخامسة والخمسون", text: "1. ينتهي عقد العمل المحدد المدة بانقضاء مدته، فإذا استمر طرفاه في تنفيذه عُدَّ العقد مجددًا لمدة غير محددة. 2. إذا تضمن العقد المحدد المدة شرطًا يقضي بتجديده لمدة مماثلة أو لمدة محددة، فإنه يتجدد للمدة المتفق عليها…" },
  { art: "المادة السادسة والخمسون", text: "في جميع الحالات التي يتجدد فيها العقد لمدة محددة، تعد المدة التي تجدد إليها العقد امتدادًا للمدة الأصلية في تحديد حقوق العامل التي تدخل مدة الخدمة في حسابها." },
  { art: "المادة السابعة والخمسون", text: "إذا كان العقد من أجل القيام بعمل معين فإنه ينتهي بإنجاز العمل المتفق عليه." },
  { art: "المادة الرابعة والسبعون", text: "ينتهي عقد العمل في أي من الأحوال الآتية: 1- إذا اتفق الطرفان على إنهائه، بشرط أن تكون موافقة العامل كتابية. 2- إذا انتهت المدة المحددة في العقد، ما لم يكن العقد قد تجدد صراحة وفق أحكام هذا النظام. 3- بناءً على إرادة أحد الطرفين في العقود غير المحددة المدة. 4- بلوغ العامل سن التقاعد. 5- القوة القاهرة. 6- إغلاق المنشأة نهائيًا…" },
  { art: "المادة الخامسة والسبعون", text: "1- إذا كان العقد غير محدد المدة وكان الأجر يدفع شهريًّا، جاز لأي من طرفيه إنهاؤه بناءً على سبب مشروع: أ- إذا كان الإنهاء من طرف العامل، فيجب عليه أن يوجه إشعارًا كتابيًّا لصاحب العمل قبل (ثلاثين) يومًا على الأقل. ب- إذا كان الإنهاء من طرف صاحب العمل، فيجب عليه أن يوجه إشعارًا كتابيًّا للعامل قبل (ستين) يومًا على الأقل…" },
  { art: "المادة السادسة والسبعون", text: "إذا لم يراعِ الطرف الذي أنهى العقد غير المحدد المدة المهلة المحددة للإشعار، فإنه يلتزم بأن يدفع للطرف الآخر عن مهلة الإشعار مبلغًا مساويًا لأجر العامل عن المهلة نفسها، ما لم يتفق الطرفان على أكثر من ذلك." },
  { art: "المادة السابعة والسبعون", text: AR_77 },
];
