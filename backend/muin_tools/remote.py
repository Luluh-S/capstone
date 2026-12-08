"""Send the masked question to the model server, and stop if personal data is still in it.

answer_question() runs on the lawyer's machine. Only generate() talks to the cloud,
so the names, the mapping, the check and unmask() never leave the machine.
"""
import json
import re
import urllib.parse
import urllib.request

from .masking import ARABIC_DIGITS, KEYWORD_NUMBERS, SHAPES

QUESTION_MARK = "السؤال:"   # build_messages() puts the question after this
NAME_LINKS = {"بن", "بنت", "ابن", "آل", "ال", "أبو", "ابو", "أم", "عبد"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class LeakError(Exception):
    pass


def question_text(messages):
    """The question part only. The system prompt and the law articles are public text."""
    content = messages[-1]["content"]
    _, mark, after = content.rpartition(QUESTION_MARK)
    return after if mark else content


def find_leaks(messages, parties=None):
    """What personal data is still in the question. Returns kinds, never the values,
    so the error message can't put a name in a log."""
    text = question_text(messages)
    plain = text.translate(ARABIC_DIGITS)
    leaks = []

    for name in parties or []:
        words = [w for w in name.split() if len(w) >= 3 and w not in NAME_LINKS]
        for word in words:
            # the word alone, maybe with و ف ب ل ك or ال before it
            if re.search(r"(?<![ء-ي])(?:[وفبلك]|ال)?" + re.escape(word) + r"(?![ء-ي])", text):
                leaks.append("اسم طرف")
                break

    for kind, pattern in KEYWORD_NUMBERS + SHAPES:
        if re.search(pattern, plain):
            leaks.append(kind)

    return sorted(set(leaks))


def check_url(server_url):
    url = urllib.parse.urlparse(server_url)
    if url.scheme == "https":
        return
    if url.scheme == "http" and url.hostname in LOCAL_HOSTS:
        return
    raise ValueError("server_url must be https (http is allowed for localhost only)")


def make_remote_generate(server_url, api_key, parties=None, timeout=1800):
    """A generate() for answer_question() that posts to a llama-server
    (OpenAI style /v1/chat/completions)."""
    check_url(server_url)
    endpoint = server_url.rstrip("/") + "/v1/chat/completions"

    def generate(messages):
        leaks = find_leaks(messages, parties)
        if leaks:
            raise LeakError("not sent: the question still has " + "، ".join(leaks)
                            + ". Add the name to parties or remove it from the question.")

        body = {
            "messages": messages,
            "temperature": 1.0,
            "top_p": 0.95,
            "top_k": 20,
            "max_tokens": 4096,
            "chat_template_kwargs": {"enable_thinking": True, "reasoning_effort": "low"},
        }
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + api_key},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            reply = json.load(response)
        return reply["choices"][0]["message"]["content"]

    return generate
