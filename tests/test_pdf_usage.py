import base64
from types import SimpleNamespace as NS

import pytest

from app import ai, coach, config, guide, smart, usage
from .conftest import conn_of
from .helpers import FakeAI
from .test_smart import OUT, use

PDF = b"%PDF-1.4\n" + b"1 0 obj << /Type /Page >> endobj\n" * 3 + b"%%EOF"


def pdf_upload(c, data=PDF):
    return c.post("/log/smart", files=[("files", ("work.pdf", data, "application/pdf"))], data={"text": ""})


def test_pdf_accepted_and_sent_once(seeded):  # TC-001
    fake = FakeAI(OUT)
    use(seeded, fake)
    r = pdf_upload(seeded)
    assert r.status_code == 200 and "Check what was found" in r.text
    assert fake.images[0][0] == "application/pdf" and base64.b64decode(fake.images[0][1]) == PDF


def test_pdf_caps_checked_before_any_call(seeded):  # TC-002
    fake = FakeAI(OUT)
    use(seeded, fake)
    big = b"%PDF-1.4\n" + b"<< /Type /Page >>\n" * 31
    r = pdf_upload(seeded, big)
    assert r.status_code == 422 and "30 pages" in r.text and not fake.calls
    assert pdf_upload(seeded, b"%PDF-" + b"0" * 10_000_001).status_code == 422 and not fake.calls
    assert smart.pdf_pages(b"<< /Type /Pages >> << /Type /Page >>") == 1  # /Pages is not a page


def test_pdf_evidence_served_and_linked(seeded):  # TC-003
    use(seeded, FakeAI(OUT)); pdf_upload(seeded)
    c = conn_of(seeded)
    aid = c.execute("SELECT id FROM artifact").fetchone()[0]
    f = {"artifact_id": str(aid), "n_sets": "1", "s0_keep": "1", "s0_source": "OG", "s0_date": "2026-12-01", "s0_section": "quant",
         "s0_kind": "practice_set", "s0_total": "15", "s0_correct": "11", "s0_unanswered": "0", "s0_minutes": "", "s0_topics": "", "s0_errors": ""}
    seeded.post("/log/smart/save", data=f)
    name = c.execute("SELECT path FROM artifact").fetchone()[0]
    assert name.endswith(".pdf") and seeded.get(f"/uploads/{name}").status_code == 200
    rid = c.execute("SELECT id FROM result WHERE source='entry'").fetchone()[0]
    assert "Graded work" in seeded.get(f"/sets/{rid}").text


def stream_client(usage_obj):
    class Stream:
        text_stream = ['{"a":1}']
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self): return NS(stop_reason="end_turn", content=[], usage=usage_obj)
    c = ai.ClaudeClient.__new__(ai.ClaudeClient)
    c._c = NS(messages=NS(stream=lambda **k: Stream()))
    return c


def test_usage_recorded_per_call(seeded):  # TC-004
    stream_client(NS(input_tokens=1200, output_tokens=300)).complete_json("s", "u", coach.REPORT_TOOL)
    rows = conn_of(seeded).execute("SELECT purpose, model, input_tokens, output_tokens FROM ai_usage").fetchall()
    assert [tuple(r) for r in rows] == [("submit_report", config.ai_model(), 1200, 300)]


def test_cost_known_and_unknown_models():  # TC-005
    assert usage.cost("claude-sonnet-5-5", 1_000_000, 100_000) == pytest.approx(3.0)
    assert usage.cost("some-future-model", 10, 10) is None


def test_profile_page_shows_usage(seeded):  # TC-006
    assert "No AI calls yet" in seeded.get("/profile").text
    stream_client(NS(input_tokens=2000, output_tokens=500)).complete_json("s", "u", guide.REASSESS_TOOL)
    html = seeded.get("/profile").text
    assert "AI usage (estimate)" in html and "1 calls" in html and "$0.009" in html


def test_pdf_and_image_in_one_request(seeded):  # TC-007
    fake = FakeAI(OUT)
    use(seeded, fake)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    seeded.post("/log/smart", files=[("files", ("a.png", png, "image/png")), ("files", ("b.pdf", PDF, "application/pdf"))], data={"text": ""})
    assert [m for m, _ in fake.images] == ["image/png", "application/pdf"]


def test_pdf_block_type_sent_to_api():  # request shape: documents for PDFs, images otherwise
    seen = {}
    class Stream:
        text_stream = ['{"a":1}']
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self): return NS(stop_reason="end_turn", content=[], usage=None)
    c = ai.ClaudeClient.__new__(ai.ClaudeClient)
    c._c = NS(messages=NS(stream=lambda **k: (seen.update(k), Stream())[1]))
    c.complete_json("s", "u", coach.REPORT_TOOL, images=[("application/pdf", "AAA"), ("image/png", "BBB")])
    kinds = [b["type"] for b in seen["messages"][0]["content"]]
    assert kinds == ["document", "image", "text"]
