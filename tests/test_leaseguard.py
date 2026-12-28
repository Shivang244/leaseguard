"""Unit & integration tests for LeaseGuard PDF extraction, risk scoring & API."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from apps.api import local_server
from apps.api.shared.analyzer import analyze_extracted_document
from apps.worker.extractor import extract_pdf_blocks

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def test_extract_and_analyze_all_three_sample_pdfs() -> None:
    expected = [
        ("apartment_lease.pdf", "lease", 3),
        ("swe_offer_letter.pdf", "offer_letter", 3),
        ("freelance_nda.pdf", "contract_nda", 3),
    ]
    for fname, dtype, min_flags in expected:
        pdf = SAMPLES / fname
        assert pdf.exists(), f"Missing sample PDF: {fname}"
        extracted = extract_pdf_blocks(pdf, review_id=fname)
        assert extracted.page_count >= 1
        assert len(extracted.blocks) >= 4
        # Every bounding box must stay normalized in [0, 1]
        for b in extracted.blocks:
            assert 0.0 <= b.bbox.x0 < b.bbox.x1 <= 1.0
            assert 0.0 <= b.bbox.y0 < b.bbox.y1 <= 1.0

        score, summary, flags, prov = analyze_extracted_document(extracted, doc_type=dtype, provider="mock")
        assert 0 < score <= 98
        assert summary
        assert len(flags) >= min_flags
        assert prov == "deterministic_rules"


def test_local_api_sample_review_and_delete(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(local_server, "DATA_DIR", tmp_path)
    monkeypatch.setattr(local_server, "PDF_DIR", tmp_path / "pdfs")
    monkeypatch.setattr(local_server, "DB_PATH", tmp_path / "test.db")
    (tmp_path / "pdfs").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    client = TestClient(local_server.app)
    assert client.get("/health").status_code == 200
    assert len(client.get("/api/samples").json()) == 3

    r = client.post("/api/samples/apartment_lease/review")
    assert r.status_code == 200
    data = r.json()
    rid = data["review_id"]
    assert data["status"] == "READY"
    assert len(data["flags"]) >= 3

    assert client.get(f"/api/reviews/{rid}/pdf").headers["content-type"] == "application/pdf"
    assert client.delete(f"/api/reviews/{rid}").json()["deleted"] is True
    assert client.get(f"/api/reviews/{rid}").status_code == 404
