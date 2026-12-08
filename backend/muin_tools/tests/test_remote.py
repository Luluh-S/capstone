import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError

import pytest

from muin_tools.citations import load_articles
from muin_tools.rag import answer_question, build_index, build_messages, load_laws, search
from muin_tools.remote import LeakError, find_leaks, make_remote_generate

HERE = os.path.dirname(os.path.abspath(__file__))
MOJ = os.path.join(HERE, "fixtures", "moj_sample.jsonl")
ARTICLES = load_articles(None, MOJ)
INDEX = build_index(load_laws(moj_path=MOJ))

QUESTION = "موكلي خالد العتيبي جواله 0551234567 يسأل: كم مدة الاستئناف على حكم المحكمة التجارية؟"
PARTIES = ["خالد العتيبي"]
REPLY = "يا [الطرف_أ]، المهلة ثلاثون يوماً [نظام المحاكم التجارية، المادة 79]."


class FakeServer:
    """A local model server that keeps every request it gets."""

    def __init__(self, reply=REPLY, status=200):
        self.requests = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
                owner.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                data = json.dumps({"choices": [{"message": {"content": reply}}]}).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def server():
    s = FakeServer()
    yield s
    s.close()


def messages_for(question):
    return build_messages(question, search(INDEX, question))


# ---------- find_leaks ----------

def test_full_name_is_a_leak():
    assert "اسم طرف" in find_leaks(messages_for("هل يحق لخالد العتيبي الاستئناف؟"), PARTIES)


def test_first_name_alone_is_a_leak():
    # mask() hides the full name only, so "خالد" alone would get through without this check
    assert "اسم طرف" in find_leaks(messages_for("موكلي خالد يسأل عن الاستئناف"), PARTIES)


def test_numbers_are_leaks():
    leaks = find_leaks(messages_for("هويته 1012345678 وجواله ٠٥٥١٢٣٤٥٦٧"), [])
    assert "هوية" in leaks and "جوال" in leaks


def test_masked_question_has_no_leaks():
    messages = messages_for("موكلي [الطرف_أ] جواله [جوال_1] يسأل عن الاستئناف")
    assert find_leaks(messages, PARTIES) == []


def test_law_text_is_not_checked():
    # a number or a name inside an article is public text, only the question is checked
    messages = [{"role": "system", "content": "..."},
                {"role": "user", "content": "المواد:\n[نظام، المادة 1]\nرقم 1012345678 خالد\n\nالسؤال: كم المدة؟"}]
    assert find_leaks(messages, PARTIES) == []


def test_error_does_not_show_the_name():
    generate = make_remote_generate("http://127.0.0.1:9", "key", parties=PARTIES)
    with pytest.raises(LeakError) as error:
        generate(messages_for("موكلي خالد العتيبي يسأل"))
    assert "خالد" not in str(error.value) and "العتيبي" not in str(error.value)


# ---------- sending ----------

def test_only_the_masked_question_reaches_the_server(server):
    generate = make_remote_generate(server.url, "secret-key", parties=PARTIES)
    result = answer_question(QUESTION, INDEX, ARTICLES, generate, parties=PARTIES)

    assert len(server.requests) == 1
    sent = server.requests[0]
    assert sent["path"] == "/v1/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer secret-key"
    for secret in ["خالد", "العتيبي", "0551234567"]:
        assert secret not in sent["body"]
    assert "[الطرف_أ]" in sent["body"]

    assert "خالد العتيبي" in result["answer"]       # names come back on the lawyer's side
    assert result["check"]["ok"]


def test_leak_stops_before_sending(server):
    # the lawyer forgot to give the name, so mask() can't hide it and the guard has nothing to match.
    # with the name in parties for the guard only, nothing must be sent.
    generate = make_remote_generate(server.url, "key", parties=PARTIES)
    with pytest.raises(LeakError):
        answer_question("موكلي خالد يسأل عن مدة الاستئناف التجاري", INDEX, ARTICLES, generate,
                        parties=PARTIES)
    assert server.requests == []


def test_server_error_is_raised():
    bad = FakeServer(status=500)
    try:
        generate = make_remote_generate(bad.url, "key")
        with pytest.raises(HTTPError):
            generate(messages_for("كم مدة الاستئناف؟"))
    finally:
        bad.close()


def test_plain_http_to_a_remote_host_is_refused():
    with pytest.raises(ValueError):
        make_remote_generate("http://example.com", "key")
    make_remote_generate("https://example.com", "key")   # fine
