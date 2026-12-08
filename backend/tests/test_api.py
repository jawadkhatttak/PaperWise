"""HTTP endpoints, with the database, embeddings and AI replaced."""
import io
import json
import re

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.api.deps import get_library, get_router, get_session
from app.core.config import get_settings
from app.db import models as m
from app.main import app
from app.services.llm import LLMRouter

from .conftest import FakeProvider


@pytest.fixture
def client(seeded, library):
    app.dependency_overrides = {
        get_session: lambda: seeded, get_library: lambda: library, get_router: lambda: LLMRouter([]),
    }
    yield TestClient(app)
    app.dependency_overrides = {}


def test_health_and_meta(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    meta = client.get("/api/meta").json()
    assert meta["curriculum"]["code"] == "NC-2006" and meta["ai"] == {"configured": False, "providers": []}
    solutions = next(c for c in meta["chapters"] if c["number"] == 6)
    assert solutions["question_counts"]["mcq"] >= 1
    assert "api_key" not in json.dumps(meta).lower()


def test_ask_returns_pages_and_past_questions(client):
    ok = client.post("/api/qa", json={"question": "What is molarity?", "class_level": 9}).json()
    assert ok["status"] == "extract" and ok["citations"][0]["page_start"] and ok["past_questions"]
    declined = client.post("/api/qa", json={"question": "Who invented the telephone?", "class_level": 9}).json()
    assert declined["status"] == "insufficient" and "external" not in declined
    assert client.post("/api/qa/external", json={"question": "Who?", "class_level": 9}).status_code in (404, 405)


@pytest.mark.parametrize("body", [
    {"question": "", "class_level": 9}, {"question": "valid question", "class_level": 8},
    {"question": "x" * 3000, "class_level": 9}, {"question": "valid", "class_level": 9, "marks": 99},
])
def test_invalid_questions_are_rejected(client, body):
    assert client.post("/api/qa", json=body).status_code == 422


def test_search_related_and_papers(client):
    grouped = client.get("/api/questions/search", params={"q": "Ink spreads in water because of", "class_level": 9}).json()
    assert len(grouped["repeated"]) == 2
    question = grouped["repeated"][0]
    related = client.get(f"/api/questions/{question['id']}/related").json()
    assert [q["text"] for q in related["repeated"]] == [question["text"]]
    papers = client.get("/api/papers", params={"class_level": 9}).json()
    assert {p["year"] for p in papers} == {2022, 2023}
    listed = client.get("/api/questions", params={"class_level": 9, "paper_id": papers[0]["id"]}).json()
    assert listed and "answer_key" not in listed[0]
    by_key = client.get("/api/questions", params={"keys": [question["key"]]}).json()
    assert by_key[0]["id"] == question["id"]
    assert client.get("/api/analytics", params={"class_level": 9}).json()["repeated"]
    assert client.get("/api/questions/999999/related").status_code == 404


def test_missing_or_escaping_documents_are_refused(client, seeded):
    document = seeded.scalar(select(m.SourceDocument))
    assert client.get(f"/api/documents/{document.id}/file").status_code == 404
    document.file_path = "../../.env.example"
    seeded.commit()
    assert client.get(f"/api/documents/{document.id}/file").status_code == 404
    assert client.get("/api/documents/999999/file").status_code == 404
    assert client.get("/api/documents").json()[0]["available"] in (True, False)


def test_follow_up_endpoint_validates_and_answers(client):
    body = {"class_level": 9, "messages": [{"role": "user", "content": "What is molarity?"},
                                           {"role": "assistant", "content": "Moles per dm3."},
                                           {"role": "user", "content": "Explain it more simply"}]}
    app.dependency_overrides[get_router] = lambda: LLMRouter([FakeProvider('{"sufficient": true, "answer": "Simply."}')])
    assert client.post("/api/qa/follow-up", json=body).json()["answer"] == "Simply."
    assert client.post("/api/qa/follow-up", json={**body, "messages": body["messages"][:2]}).status_code == 422
    assert client.post("/api/qa/follow-up", json={**body, "messages": body["messages"][2:]}).status_code == 422
    app.dependency_overrides[get_router] = lambda: LLMRouter([FakeProvider("not json")])
    assert client.post("/api/qa/follow-up", json=body).status_code == 503


def test_documents_can_be_previewed_page_by_page(client, seeded, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    folder = tmp_path / "raw" / "official"
    folder.mkdir(parents=True)
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.new_page()
        pdf.save(folder / "preview.pdf")
    document = seeded.scalar(select(m.SourceDocument))
    document.file_path = "official/preview.pdf"
    seeded.commit()

    base = f"/api/documents/{document.id}"
    assert client.get(base).json()["pages"] == 2
    second = client.get(f"{base}/pages/2/image")
    assert second.status_code == 200 and second.headers["content-type"] == "image/jpeg"
    assert client.get(f"{base}/pages/3/image").status_code == 404
    assert client.get(f"{base}/pages/0/image").status_code == 404

    (folder / "scan.jpg").write_bytes(second.content)
    document.file_path = "official/scan.jpg"
    seeded.commit()
    assert client.get(base).json()["pages"] == 1
    assert client.get(f"{base}/pages/1/image").content == second.content
    assert client.get(f"{base}/pages/2/image").status_code == 404


def test_practice_evaluate_and_mock(client, seeded):
    session = client.post("/api/practice/session", json={"class_level": 9, "mode": "chapter", "chapters": [5], "types": ["mcq"]}).json()
    q = session["questions"][0]
    result = client.post("/api/evaluate", json={"question_id": q["id"], "answer": "C"}).json()
    assert result["correct"] is True and result["marks_awarded"] == 1
    assert client.post("/api/evaluate", json={"question_id": 0, "answer": "C"}).status_code == 404
    assert client.post("/api/practice/session", json={"class_level": 9, "mode": "weak"}).status_code == 400

    templates = client.get("/api/mock/templates").json()
    exam = client.post("/api/mock/exams", json={"template_key": templates[0]["key"]}).json()
    assert client.get(f"/api/mock/exams/{exam['id']}").json()["sections"]
    first = exam["sections"][0]["items"][0]["item_id"]
    graded = client.post(f"/api/mock/exams/{exam['id']}/submit", json={"answers": {str(first): "C"}}).json()
    assert graded["total_marks"] == 9 and graded["sections"][0]["attempted"] == 1
    assert client.post("/api/mock/exams", json={"template_key": "nope"}).status_code == 400
    assert client.get("/api/mock/exams/unknown").status_code == 404


def test_generation_requires_a_provider(client):
    response = client.post("/api/practice/generate", json={"class_level": 9, "chapter": 6})
    assert response.status_code == 503 and "API key" in response.json()["detail"]


def test_generated_questions_must_quote_the_textbook(client, seeded, library):
    good = {"text": "What does molarity measure in a solution?", "options": ["Moles per dm3", "Mass", "Colour", "Heat"], "answer": "A",
            "evidence": "Molarity is the number of moles of solute dissolved in one dm3 of solution"}
    invented = {**good, "text": "Which unit did the textbook never mention here?", "evidence": "Molarity was discovered by a famous chemist long ago"}

    def reply(system, prompt):
        passages = re.findall(r"\[(S\d+)\] (.+)", prompt)
        ref = next(ref for ref, text in passages if "moles of solute dissolved" in text)
        return json.dumps({"questions": [{**good, "ref": ref}, {**invented, "ref": ref}]})

    app.dependency_overrides[get_router] = lambda: LLMRouter([FakeProvider(reply)])
    data = client.post("/api/practice/generate", json={"class_level": 9, "chapter": 6, "count": 2}).json()
    assert data["rejected"] == 1 and len(data["questions"]) == 1
    created = data["questions"][0]
    assert created["source_type"] == "ai_generated" and created["source_label"] == "AI-generated practice"
    assert created["year"] is None and created["board"] is None


def test_photo_upload_validation(client, monkeypatch):
    bad = client.post("/api/ocr", files={"file": ("x.png", b"not an image", "image/png")})
    assert bad.status_code == 400
    large = client.post("/api/ocr", files={"file": ("x.png", b"0" * (9 * 1024 * 1024), "image/png")})
    assert large.status_code == 413

    from app.services import ocr

    class Engine:
        def read(self, image):
            return [ocr.Box(0, 0, 100, 20, "Define molarity of HCI.", 0.95)]

    monkeypatch.setattr(ocr, "get_engine", lambda name: Engine())
    buffer = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(buffer, "PNG")
    good = client.post("/api/ocr", files={"file": ("q.png", buffer.getvalue(), "image/png")}).json()
    assert good["text"] == "Define molarity of HCl." and good["warnings"]


def test_solver_endpoints(client):
    solved = client.post("/api/solver/solve", json={"text": "Calculate pH and pOH of 0.01 molar HCl?"}).json()
    assert solved[0]["answers"][0] == {"label": "pH", "value": 2.0, "unit": ""}
    assert client.post("/api/solver/solve", json={"formula_id": "molarity", "inputs": {}}).status_code == 400
    assert client.post("/api/solver/solve", json={"text": "Explain bonding."}).status_code == 422
    assert any(f["subject"] == "physics" for f in client.get("/api/solver/formulas").json())


def test_other_hosts_are_rejected(client):
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
