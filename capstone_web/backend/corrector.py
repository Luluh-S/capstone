"""The OCR word corrector of ocr_training/Arabic_OCR_Correction.ipynb (version 4), made importable for the web API.

A word of the OCR text that is not in the vocabulary may be replaced by a look-alike vocabulary word when the local
Arabic language model (ASL-4B, run by llama-server on 127.0.0.1) finds the passage clearly more likely with it.
The language model never sees the picture: this is a judgement about Arabic text, not a check against the page.

The scoring functions and rules match the measured notebook. Startup adds cancellation checks for web requests;
test_corrector.py removes only those hooks when checking the frozen source checksum. Model verification is a
runtime safeguard outside the measured scoring functions. Changes to scoring require a new evaluated version.

Importing this module needs the drive and the files of the notebook's run (results/ocr_correction_v4). The model file
is the one that run froze (its path and checksum are in frozen_correction.json); versions 1 to 3 used ALLaM-7B.
"""
import page_reader                     # first: it checks the drive and makes the packages on it importable

import atexit, json, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

import psutil

sys.path.append(str(Path(__file__).resolve().parents[2] / "src"))
from nuqta_eval.model import file_checksum

RUN = page_reader.ROOT / "results" / "ocr_correction_v4"       # written by the notebook; only read here
FROZEN = json.loads((RUN / "frozen_correction.json").read_text(encoding="utf-8"))
VERDICT = json.loads((RUN / "verdict.json").read_text(encoding="utf-8"))
RULES, CHOICE = FROZEN["rules"], FROZEN["choice"]              # the fixed rules, and the thresholds chosen on development pages
ON_BY_DEFAULT = VERDICT["corrected_by_default"]                # the notebook's gate: show the corrected text unless asked otherwise
VOCABULARY = json.loads((RUN / "vocabulary.json").read_text(encoding="utf-8"))   # {word without marks: how often the training pool has it}
LIMITS = {"free_memory_gb": 4.0, "free_disk_gb": 3.0}          # needed before the language model starts: ASL-4B takes 2.9 GB (measured); swap is on the internal disk

LM_FILE = Path(FROZEN["language_model_file"])                 # ASL-4B-v1.Q4_K_M.gguf, measured with these thresholds
LM_PROGRAM, LM_URL = "/opt/homebrew/bin/llama-server", "http://127.0.0.1:8738"
LM_LOG = Path(__file__).resolve().parent.parent / ".run" / "language-model.log"
LM_SERVER = None                       # the llama-server this program started

# ---- copied from the notebook (sections 4 to 6): the rules, then the functions. Do not edit. ----

MARK = "\u064b-\u065f\u0670\u0640"                             # vowel marks, the small alef and the tatweel inside a word
WORD = re.compile(f"[ء-غف-يٱ{MARK}]*[ء-غف-يٱ][ء-غف-يٱ{MARK}]*")   # one Arabic word: letters, with marks on them
PLAINER = {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ئ": "يى", "ؤ": "و", "ث": "ت", "ش": "س", "ض": "ص", "ظ": "ط", "غ": "ع", "خ": "ح", "ج": "ح",
           "ذ": "د", "ز": "ر", "ق": "ف"}
IDENTIFIER = re.compile("[وفبلك]{0,3}(?:ال|لل)?(?:مادة|مادتين|مادتان|مواد|فقرة|فقرتين|فقرتان|فقرات|بند|بنود|باب|فصل|رقم)")
NEGATION = re.compile("[وفبلك]{0,2}(?:لا|لم|لن|ما|ليس|ليست|ليسا|ليسوا|لست|لستم|لسنا|لسن|غير|عدم|دون|بلا|سوى)(?:ه|ها|هم|هما|هن|ك|كم|نا|ي)?")


def letters(word):
    """An Arabic word without its marks: the form the vocabulary holds."""
    return re.sub(f"[{MARK}]", "", word)


def look_alikes(word):
    """Vocabulary words that `word` (given without marks) becomes when the ink of a mark is taken away from one letter:
    a letter replaced by its plainer form, or a letter dropped that repeats its neighbour with ink added. Most frequent first."""
    found = set()
    for place, letter in enumerate(word):
        found.update(word[:place] + plainer + word[place + 1:] for plainer in PLAINER.get(letter, ""))
        if place and word[place - 1] in PLAINER.get(letter, ""):   # صض: the second letter is the first one with a dot added
            found.add(word[:place] + word[place + 1:])
        if place and letter in PLAINER.get(word[place - 1], ""):   # ثت: the first letter is the second one with dots added
            found.add(word[:place - 1] + word[place:])
    found = [other for other in found if other in VOCABULARY and len(other) >= 3 and not NEGATION.fullmatch(other)]
    return sorted(found, key=lambda other: (-VOCABULARY[other], other))[:RULES["candidates"]]


def words_to_check(tokens):
    """[(number of the token, start and end of the word inside it, its candidates)] of every suspect word of a text."""
    found, protected = [], 0                                   # protected: tokens still covered by a word like المادة
    for number, token in enumerate(tokens):
        mixed = any(ch.isdigit() or (ch.isalpha() and not WORD.fullmatch(ch)) for ch in token)   # a digit, or a letter of another script
        for word in WORD.finditer(token):
            plain = letters(word.group())
            if IDENTIFIER.fullmatch(plain):
                protected = RULES["identifier_words"] + 1      # the rest of this token, and the tokens after it
            elif not protected and not mixed and len(plain) >= RULES["shortest"] and plain not in VOCABULARY and not NEGATION.fullmatch(plain):
                candidates = look_alikes(plain)
                if candidates:
                    found.append((number, word.start(), word.end(), candidates))
        protected = max(protected - 1, 0)
    return found


def lm_post(path, body=None, timeout=120):
    """The JSON answer of the local language-model server to a GET, or to a POST of `body`."""
    request = urllib.request.Request(LM_URL + path, headers={"Content-Type": "application/json"}, data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return json.load(reply)


def lm_ready():
    try:
        return lm_post("/health", timeout=2).get("status") == "ok"
    except (OSError, ValueError):                              # not started, or still loading the model
        return False


def lm_stop():
    """Stop the language model this program started; its memory is given back at once."""
    global LM_SERVER
    if LM_SERVER is not None and LM_SERVER.poll() is None:
        LM_SERVER.terminate()
        try:
            LM_SERVER.wait(20)
        except subprocess.TimeoutExpired:
            LM_SERVER.kill()
            LM_SERVER.wait()
    LM_SERVER = None


def lm_start(check_cancel=lambda: None):
    """Start the language model (this computer only) unless it runs already. RuntimeError with the reason when it cannot start."""
    global LM_SERVER
    check_cancel()
    if LM_SERVER is not None and LM_SERVER.poll() is None and lm_ready():
        return
    lm_stop()
    memory, disk = psutil.virtual_memory().available / 1e9, shutil.disk_usage("/").free / 1e9
    problems = [not LM_FILE.is_file() and "its file is not on the drive", lm_ready() and "another program answers on its port",
                memory < LIMITS["free_memory_gb"] and f"only {memory:.1f} GB of memory is available",
                disk < LIMITS["free_disk_gb"] and f"only {disk:.1f} GB is free on the internal disk"]
    if any(problems):
        raise RuntimeError("the language model was not started: " + "; ".join(problem for problem in problems if problem))
    check_cancel()
    with open(LM_LOG, "ab") as log:                            # the server keeps its own handle of the log
        LM_SERVER = subprocess.Popen([LM_PROGRAM, "-m", str(LM_FILE), "-c", "1024", "-ngl", "99", "-np", "1", "--cache-ram", "0", "--host", "127.0.0.1",
                                      "--port", LM_URL.rsplit(":", 1)[1]], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(240):                                       # two minutes; a warm start takes a few seconds
        check_cancel()
        if lm_ready():
            return
        if LM_SERVER.poll() is not None:
            break
        time.sleep(0.5)
    lm_stop()
    raise RuntimeError("the language model did not start; see its log")


def log_probability(before, text):
    """How likely the language model finds `text` right after `before` (natural logarithm; closer to 0 is more likely)."""
    start = lm_post("/tokenize", {"content": before, "add_special": True})["tokens"]
    whole = lm_post("/tokenize", {"content": before + text, "add_special": True})["tokens"]
    same = next((place for place, (one, other) in enumerate(zip(start, whole)) if one != other), min(len(start), len(whole)))
    total = 0.0
    for place in range(same, len(whole)):                      # one piece at a time: the model's list of likely continuations
        said = lm_post("/completion", {"prompt": whole[:place], "n_predict": 1, "temperature": 0, "n_probs": RULES["top"],
                                       "cache_prompt": True}).get("completion_probabilities")
        top = said[0]["top_logprobs"] if said else []          # nothing is reported when the model would end the text here
        total += next((entry["logprob"] for entry in top if entry["id"] == whole[place]), top[-1]["logprob"] - 1 if top else RULES["floor"])
    return total


def compare(tokens, number, start, end, candidates):
    """[(candidate, gain)], the best first. The gain is the log-probability of the passage (the word and the words
    after it, given the words before) with the candidate, minus the same with the OCR's word."""
    token = tokens[number]
    before = " ".join(tokens[max(0, number - RULES["words_before"]):number]) or "."
    after = "".join(" " + other for other in tokens[number + 1:number + 1 + RULES["words_after"]])
    as_read = log_probability(before, " " + token + after)
    gains = [(candidate, round(log_probability(before, " " + token[:start] + candidate + token[end:] + after) - as_read, 3)) for candidate in candidates]
    return sorted(gains, key=lambda pair: -pair[1])


def decide(compared, choice):
    """The candidate to accept, or None (abstain): the best one must beat the OCR's word by choice["gain"] and the next
    candidate by choice["lead"]."""
    (best, gain), runner_up = compared[0], compared[1][1] if len(compared) > 1 else float("-inf")
    return best if gain >= choice["gain"] and gain - runner_up >= choice["lead"] else None


def check_page(text, progress=lambda done, total: None):
    """Every suspect word of a page compared by the language model: [{"at": where the word starts in `text`, "from":
    the OCR's word, "compared": [(candidate, gain)]}]. The model must be running (lm_start)."""
    places = [(token.start(), token.group()) for token in re.finditer(r"\S+", text)]
    tokens = [token for _, token in places]
    suspects = words_to_check(tokens)[:RULES["most_words"]]
    checked = []
    for done, (number, start, end, candidates) in enumerate(suspects, 1):
        checked.append({"at": places[number][0] + start, "from": tokens[number][start:end], "compared": compare(tokens, number, start, end, candidates)})
        progress(done, len(suspects))
    return checked


def apply_checked(text, checked, choice):
    """(the corrected text, the changes [{"at", "from", "to"}]). Only the accepted words change; everything else of
    `text` stays where it is, character for character."""
    changes = [{"at": item["at"], "from": item["from"], "to": decide(item["compared"], choice)} for item in checked]
    changes = [change for change in changes if change["to"]]
    corrected = text
    for change in reversed(changes):                           # from the end, so the places of the earlier words stay valid
        corrected = corrected[:change["at"]] + change["to"] + corrected[change["at"] + len(change["from"]):]
    assert WORD.sub("", corrected) == WORD.sub("", text), "something outside the Arabic words changed"
    return corrected, changes

# ---- end of the copied part ----

COPIED = (letters, look_alikes, words_to_check, lm_post, lm_ready, lm_stop, lm_start, log_probability, compare, decide, check_page, apply_checked)
RULEBOOK = json.dumps([RULES, PLAINER, IDENTIFIER.pattern, NEGATION.pattern, WORD.pattern], ensure_ascii=False, sort_keys=True)   # as the notebook builds it
LM_LOG.parent.mkdir(exist_ok=True)
atexit.register(lm_stop)               # the language model never outlives the program that started it


def verify_model():
    """Verify weights before use; cached only while file size and modification time match."""
    if file_checksum(LM_FILE)[0] != FROZEN["language_model_sha256"]:
        raise RuntimeError("ASL weights differ from the evaluated model; correction skipped")
