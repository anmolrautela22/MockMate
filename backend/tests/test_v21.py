"""v2.1 user feedback: PDF resume upload, footer removal, all 7 rounds
visible, real question bank (DSA/CS/ML + rounds, difficulty tags)."""

import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["MOCK_AI"] = "1"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.pdf import MAX_PDF_BYTES, PdfError, extract_pdf_text
from test_platform import JD_TEXT, STRONG_RESUME


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_AI", "1")
    monkeypatch.setenv("MOCKMATE_DB_PATH", str(tmp_path / "test.db"))
    return TestClient(app)


def make_pdf(lines):
    """Minimal valid one-page PDF with a real text layer."""
    def esc(t):
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = "BT /F1 11 Tf 50 760 Td 14 TL " + " ".join(
        f"({esc(line)}) Tj T*" for line in lines) + " ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF").encode()
    return bytes(out)


RESUME_PDF = make_pdf([ln for ln in STRONG_RESUME.splitlines() if ln.strip()][:40])


def upload(client, url, data=RESUME_PDF, name="resume.pdf",
           ctype="application/pdf", **form):
    return client.post(url, files={"file": (name, data, ctype)}, data=form)


# ---------- PDF extraction unit ----------

def test_extract_pdf_text_and_preview():
    result = extract_pdf_text(RESUME_PDF, "resume.pdf", "application/pdf")
    assert "Priya Sharma" in result["text"]
    assert result["pages"] == 1
    assert result["word_count"] > 50
    assert result["preview"] and "Priya" in result["preview"][0]


def test_extract_pdf_rejects_non_pdf_and_wrong_type():
    with pytest.raises(PdfError, match="isn't a PDF"):
        extract_pdf_text(RESUME_PDF, "resume.docx", "application/pdf")
    with pytest.raises(PdfError, match="isn't really a PDF"):
        extract_pdf_text(b"just some text, honestly", "resume.pdf",
                         "application/pdf")
    with pytest.raises(PdfError, match="empty"):
        extract_pdf_text(b"", "resume.pdf", "application/pdf")


def test_extract_pdf_rejects_oversized():
    big = b"%PDF-1.4\n" + b"0" * MAX_PDF_BYTES
    with pytest.raises(PdfError, match="5 MB"):
        extract_pdf_text(big, "resume.pdf", "application/pdf")


def test_extract_pdf_corrupt_and_scanned():
    with pytest.raises(PdfError):
        extract_pdf_text(b"%PDF-1.4\ntotal garbage, no objects here",
                         "resume.pdf", "application/pdf")
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(612, 792)  # scanned-image stand-in: no text
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(PdfError, match="scanned"):
        extract_pdf_text(buf.getvalue(), "resume.pdf", "application/pdf")


def test_extract_pdf_password_protected():
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(RESUME_PDF)).pages:
        writer.add_page(page)
    writer.encrypt("secret-password")
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(PdfError, match="password"):
        extract_pdf_text(buf.getvalue(), "resume.pdf", "application/pdf")


# ---------- PDF endpoints ----------

def test_resume_score_pdf_endpoint(client):
    resp = upload(client, "/api/resume-score/pdf", target_role="AI/ML intern")
    assert resp.status_code == 200
    data = resp.json()
    assert 0 <= data["overall_score"] <= 100
    assert data["extracted"]["filename"] == "resume.pdf"
    assert data["extracted"]["word_count"] > 50
    assert data["extracted"]["preview"]
    assert "Priya Sharma" in data["extracted_text"]
    history = client.get("/api/history").json()
    assert history["tool_runs"][0]["kind"] == "resume_score"


def test_resume_score_pdf_errors_are_plain_language(client):
    resp = upload(client, "/api/resume-score/pdf", data=b"not a pdf at all")
    assert resp.status_code == 400
    assert "PDF" in resp.json()["detail"]
    resp = upload(client, "/api/resume-score/pdf", name="resume.txt",
                  ctype="text/plain")
    assert resp.status_code == 400


def test_jd_match_pdf_endpoint(client):
    resp = upload(client, "/api/jd-match/pdf", jd_text=JD_TEXT,
                  role_label="SDE Intern — Example")
    assert resp.status_code == 200
    data = resp.json()
    assert data["matched"] and data["missing"]
    assert data["extracted"]["pages"] == 1
    assert "Priya Sharma" in data["extracted_text"]


def test_resume_round_pdf_endpoint(client):
    resp = upload(client, "/api/resume/pdf")
    assert resp.status_code == 200
    data = resp.json()
    assert data["resume"]["source"] == "resume"
    assert data["extracted"]["word_count"] > 50
    assert "Priya Sharma" in data["extracted_text"]


# ---------- rounds + footer + version ----------

def test_modes_lists_all_seven_rounds_plus_jd(client):
    modes = client.get("/api/modes").json()["modes"]
    assert [m["id"] for m in modes] == [
        "project", "hr", "dsa", "resume", "faang_dsa", "startup",
        "service_hr", "jd"]
    assert all(m["questions_per_session"] == 5 for m in modes)
    assert all(m["label"] and m["description"] for m in modes)


def test_footer_note_removed_and_version_bumped(client):
    page = client.get("/").text
    assert "free hosted tier" not in page
    assert "history can reset" not in page
    assert "styles.css?v=2.1.3" in page and "app.js?v=2.1.3" in page
    assert "Choose your round" in page
    assert client.get("/health").json()["version"] == "2.1.3"


# ---------- expanded question bank ----------

def test_question_bank_categories_and_counts(client):
    data = client.get("/api/questions").json()
    assert data["total"] >= 120
    groups = {c["group"] for c in data["categories"]}
    assert groups == {"DSA", "CS fundamentals", "ML / AI", "Interview rounds"}
    by_id = {c["id"]: c for c in data["categories"]}
    for cid in ("dsa-arrays", "dsa-hashing", "dsa-two-pointers",
                "dsa-stack-queue", "dsa-linked-list", "dsa-trees",
                "dsa-graphs", "dsa-dp", "dsa-sorting", "dsa-recursion",
                "cs-oop", "cs-dbms", "cs-os", "cs-networks",
                "ml-concepts", "ml-deep-learning", "ml-evaluation",
                "hr", "project", "faang_dsa"):
        assert cid in by_id, cid
        assert len(by_id[cid]["questions"]) >= 5
    assert "practice" not in by_id
    for cat in data["categories"]:
        assert cat["mode"]
        for q in cat["questions"]:
            assert q["difficulty"] in ("Easy", "Medium", "Hard")
            assert "?" in q["text"]


def test_question_bank_filters(client):
    dsa = client.get("/api/questions", params={"group": "DSA"}).json()
    assert dsa["categories"]
    assert all(c["group"] == "DSA" for c in dsa["categories"])
    hard = client.get("/api/questions",
                      params={"difficulty": "Hard"}).json()
    assert hard["total"] >= 10
    assert all(q["difficulty"] == "Hard"
               for c in hard["categories"] for q in c["questions"])
    graphs = client.get("/api/questions",
                        params={"category": "dsa-graphs"}).json()
    assert [c["id"] for c in graphs["categories"]] == ["dsa-graphs"]
    assert graphs["categories"][0]["mode"] == "dsa"
    search = client.get("/api/questions",
                        params={"q": "deadlock"}).json()
    assert search["total"] >= 1
    assert all("deadlock" in q["text"].lower()
               for c in search["categories"] for q in c["questions"])


def test_practise_bank_question_cs_category(client):
    question = "What are the four conditions for deadlock, and how can a system prevent or avoid it?"
    resp = client.post("/api/sessions",
                       json={"mode": "practice", "question": question})
    assert resp.status_code == 200
    data = resp.json()
    assert data["prompt"]["question"] == question
    assert data["mode_label"] == "Question practice"


def test_primary_cta_text_visible_when_visited(client):
    """Regression: a:visited specificity beat .btn-primary colour, making
    the hero CTA white text on a white pill after #interview was visited."""
    css = client.get("/styles.css?v=2.1.3").text
    page = client.get("/").text
    # Scoped reset in both stylesheet and inline critical CSS.
    assert "a:not(.btn), a:not(.btn):visited { color: inherit; }" in css
    assert "a:not(.btn), a:not(.btn):visited { color: inherit; }" in page
    assert "a, a:visited { color: inherit; }" not in css
    assert "a, a:visited { color: inherit; }" not in page
    # Explicit visited colour for primary link-buttons.
    assert "a.btn-primary, a.btn-primary:visited" in css
    assert "a.btn-primary, a.btn-primary:visited { color: #000;" in page
