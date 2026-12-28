"""Local FastAPI gateway mirroring the exact API Gateway + Lambda + S3 + SQS + SFN flow."""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from apps.api.shared.analyzer import analyze_extracted_document
from apps.api.shared.schemas import DocumentType, ReviewStatus, utc_now_iso
from apps.worker.extractor import extract_pdf_blocks

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
PDF_DIR = DATA_DIR / "pdfs"
SAMPLES_DIR = ROOT / "samples"
DB_PATH = DATA_DIR / "leaseguard.db"
PDF_DIR.mkdir(parents=True, exist_ok=True)


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reviews (
            review_id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            doc_type TEXT NOT NULL,
            status TEXT NOT NULL,
            pdf_path TEXT NOT NULL,
            page_count INTEGER DEFAULT 0,
            risk_score INTEGER DEFAULT 0,
            summary TEXT DEFAULT '',
            llm_provider TEXT DEFAULT '',
            ocr_engine TEXT DEFAULT '',
            flags_json TEXT DEFAULT '[]',
            error_message TEXT,
            created_at TEXT NOT NULL,
            expires_at_epoch INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    return conn


app = FastAPI(title="LeaseGuard API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _row_to_dict(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "review_id": r["review_id"],
        "owner_id": r["owner_id"],
        "filename": r["filename"],
        "doc_type": r["doc_type"],
        "status": r["status"],
        "page_count": r["page_count"],
        "risk_score": r["risk_score"],
        "summary": r["summary"],
        "llm_provider": r["llm_provider"],
        "ocr_engine": r["ocr_engine"],
        "flags": json.loads(r["flags_json"] or "[]"),
        "error_message": r["error_message"],
        "created_at": r["created_at"],
        "expires_at_epoch": r["expires_at_epoch"],
        "pdf_url": f"/api/reviews/{r['review_id']}/pdf",
    }


def _process_pdf_sync(review_id: str, pdf_path: Path, doc_type: str, provider: str | None = None) -> dict[str, Any]:
    conn = _db()
    try:
        conn.execute("UPDATE reviews SET status = ? WHERE review_id = ?", (ReviewStatus.EXTRACTING.value, review_id))
        conn.commit()

        extracted = extract_pdf_blocks(pdf_path, review_id=review_id)
        conn.execute("UPDATE reviews SET status = ? WHERE review_id = ?", (ReviewStatus.ANALYZING.value, review_id))
        conn.commit()

        score, summary, flags, prov = analyze_extracted_document(extracted, doc_type=doc_type, provider=provider)
        conn.execute(
            """
            UPDATE reviews
            SET status = ?, page_count = ?, risk_score = ?, summary = ?, flags_json = ?, llm_provider = ?, ocr_engine = ?
            WHERE review_id = ?
            """,
            (
                ReviewStatus.READY.value,
                extracted.page_count,
                score,
                summary,
                json.dumps([f.model_dump() for f in flags]),
                prov,
                extracted.engine,
                review_id,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM reviews WHERE review_id = ?", (review_id,)).fetchone()
        return _row_to_dict(row)
    except Exception as exc:
        conn.execute(
            "UPDATE reviews SET status = ?, error_message = ? WHERE review_id = ?",
            (ReviewStatus.FAILED.value, str(exc)[:300], review_id),
        )
        conn.commit()
        raise
    finally:
        conn.close()


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "mode": os.getenv("STORAGE_MODE", "local"),
        "region": os.getenv("AWS_REGION", "ap-south-1"),
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
    }


@app.get("/api/samples")
def list_samples() -> list[dict[str, str]]:
    return [
        {
            "id": "apartment_lease",
            "filename": "apartment_lease.pdf",
            "title": "Apartment Lease (Bengaluru)",
            "doc_type": DocumentType.LEASE.value,
            "subtitle": "Auto-renewal, deposit forfeiture & entry traps",
        },
        {
            "id": "swe_offer_letter",
            "filename": "swe_offer_letter.pdf",
            "title": "SWE Offer Letter",
            "doc_type": DocumentType.OFFER_LETTER.value,
            "subtitle": "24-mo non-compete, side-project IP capture & clawback",
        },
        {
            "id": "freelance_nda",
            "filename": "freelance_nda.pdf",
            "title": "Freelance NDA & Addendum",
            "doc_type": DocumentType.CONTRACT_NDA.value,
            "subtitle": "Unlimited liability, Net-90 & perpetual confidentiality",
        },
    ]


@app.post("/api/samples/{sample_id}/review")
def review_sample(sample_id: str, request: Request) -> dict[str, Any]:
    mapping = {
        "apartment_lease": ("apartment_lease.pdf", DocumentType.LEASE.value),
        "swe_offer_letter": ("swe_offer_letter.pdf", DocumentType.OFFER_LETTER.value),
        "freelance_nda": ("freelance_nda.pdf", DocumentType.CONTRACT_NDA.value),
    }
    if sample_id not in mapping:
        raise HTTPException(status_code=404, detail="Unknown sample")
    fname, doc_type = mapping[sample_id]
    src = SAMPLES_DIR / fname
    if not src.exists():
        raise HTTPException(status_code=404, detail="Sample PDF missing — run samples/generate_samples.py")

    owner = request.headers.get("x-guest-id", "guest")
    review_id = f"rev_{uuid.uuid4().hex[:10]}"
    dst = PDF_DIR / f"{review_id}.pdf"
    dst.write_bytes(src.read_bytes())

    conn = _db()
    now = int(time.time())
    conn.execute(
        """
        INSERT INTO reviews (review_id, owner_id, filename, doc_type, status, pdf_path, created_at, expires_at_epoch)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (review_id, owner, fname, doc_type, ReviewStatus.PENDING.value, str(dst), utc_now_iso(), now + 86400),
    )
    conn.commit()
    conn.close()
    provider = request.headers.get("x-llm-provider") or os.getenv("LLM_PROVIDER", "gemini")
    return _process_pdf_sync(review_id, dst, doc_type, provider=provider)


@app.post("/api/uploads/direct")
async def upload_direct(file: UploadFile, request: Request, doc_type: str = "lease") -> dict[str, Any]:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    data = await file.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="PDF exceeds 15 MB limit.")

    owner = request.headers.get("x-guest-id", "guest")
    review_id = f"rev_{uuid.uuid4().hex[:10]}"
    dst = PDF_DIR / f"{review_id}.pdf"
    dst.write_bytes(data)
    conn = _db()
    now = int(time.time())
    conn.execute(
        """
        INSERT INTO reviews (review_id, owner_id, filename, doc_type, status, pdf_path, created_at, expires_at_epoch)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (review_id, owner, file.filename or "upload.pdf", doc_type, ReviewStatus.PENDING.value, str(dst), utc_now_iso(), now + 86400),
    )
    conn.commit()
    conn.close()
    provider = request.headers.get("x-llm-provider") or os.getenv("LLM_PROVIDER", "gemini")
    return _process_pdf_sync(review_id, dst, doc_type, provider=provider)


@app.get("/api/reviews")
def list_reviews() -> list[dict[str, Any]]:
    conn = _db()
    rows = conn.execute("SELECT * FROM reviews ORDER BY created_at DESC LIMIT 50").fetchall()
    conn.close()
    return [_row_to_dict(r) for r in rows]


@app.get("/api/reviews/{review_id}")
def get_review(review_id: str) -> dict[str, Any]:
    conn = _db()
    row = conn.execute("SELECT * FROM reviews WHERE review_id = ?", (review_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Review not found")
    return _row_to_dict(row)


@app.get("/api/reviews/{review_id}/pdf")
def get_review_pdf(review_id: str):
    conn = _db()
    row = conn.execute("SELECT pdf_path, filename FROM reviews WHERE review_id = ?", (review_id,)).fetchone()
    conn.close()
    if not row or not Path(row["pdf_path"]).exists():
        raise HTTPException(status_code=404, detail="PDF not found")
    return FileResponse(row["pdf_path"], media_type="application/pdf", filename=row["filename"])


@app.delete("/api/reviews/{review_id}")
def delete_review(review_id: str) -> dict[str, Any]:
    conn = _db()
    row = conn.execute("SELECT pdf_path FROM reviews WHERE review_id = ?", (review_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Review not found")
    Path(row["pdf_path"]).unlink(missing_ok=True)
    conn.execute("DELETE FROM reviews WHERE review_id = ?", (review_id,))
    conn.commit()
    conn.close()
    return {"deleted": True, "review_id": review_id}


_WEB_DIST = Path(os.getenv("LEASEGUARD_WEB_DIR", str(ROOT / "apps" / "web" / "dist")))
if _WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=str(_WEB_DIST), html=True), name="web")
