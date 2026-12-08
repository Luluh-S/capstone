from fastapi.testclient import TestClient

from app import config
from app.main import app

client = TestClient(app)


def test_memo_types_list_every_type():
    types = client.get("/memos/types").json()
    keys = {t["key"] for t in types}
    assert {"appeal", "cassation", "statement_of_claim", "legal_notice"} <= keys
    appeal = next(t for t in types if t["key"] == "appeal")
    assert appeal["judgment"] and appeal["deadline"]


def test_unknown_memo_type_is_refused(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_GUESTS", True)
    r = client.post("/memos/draft", json={"memo_type": "nope", "case": {"facts": "وقائع القضية بالتفصيل هنا"}})
    assert r.status_code == 422


FACTS = "وقائع القضية بالتفصيل هنا وما حكمت به المحكمة"
CLIENT = {"role": "المعترض", "name": "شركة الأفق للتجارة"}


def bad_input(case):
    from app.main import MemoRequest
    from pydantic import ValidationError
    try:
        MemoRequest(memo_type="appeal", case={"facts": FACTS, **case})
    except ValidationError:
        return True
    return False


def test_good_input_passes():
    assert not bad_input({"parties": [{**CLIENT, "id": "1012345678"}], "case_number": "4470123",
                          "judgment": {"number": "447001", "date": "1447/06/01"}, "lawyer": "عبدالله"})


def test_wrong_formats_are_refused():
    assert bad_input({"parties": [{**CLIENT, "id": "12345"}]})            # an ID is 10 digits
    assert bad_input({"parties": [{**CLIENT, "id": "10123456789"}]})
    assert bad_input({"parties": [{**CLIENT, "id": "10123abc78"}]})
    assert bad_input({"parties": [{**CLIENT, "name": "شركة 123"}]})       # no digits in names
    assert bad_input({"case_number": "12-ab"})
    assert bad_input({"judgment": {"date": "2025-01-01"}})                 # Hijri, like 1447/06/01
    assert bad_input({"judgment": {"date": "1447/13/01"}})
    assert bad_input({"lawyer": "<script>"})
    assert bad_input({"facts": "قصير"})


def test_the_pdf_has_the_memo():
    import pypdfium2 as pdfium
    from app.memo_pdf import build_pdf
    draft = {"name": "صحيفة الدعوى", "sections": [
        {"title": "رأس المذكرة", "writer": "form", "text": "المحكمة التجارية بالرياض\nصحيفة الدعوى"},
        {"title": "الوقائع", "writer": "model", "text": "أبرم الطرفان **عقد توريد** بتاريخ 1445/03/10هـ.\n" * 40},
        {"title": "الختام", "writer": "form", "text": "التوقيع: ........"},
    ]}
    data = build_pdf(draft)
    assert data[:5] == b"%PDF-"
    doc = pdfium.PdfDocument(data)
    assert len(doc) >= 2                                       # long text goes on to a second page
    text = doc[0].get_textpage().get_text_range()
    assert "1445/03/10" in text
