"""PDF text + exact bounding-box extraction using PyMuPDF (free forever) + optional OCR fallback."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import fitz  # PyMuPDF

from apps.api.shared.schemas import BoundingBox, ExtractedBlock, ExtractedDocument


def extract_pdf_blocks(pdf_path: Path, review_id: str, ocr_engine: str = "pymupdf") -> ExtractedDocument:
    """Extracts paragraph-level blocks with normalized 0..1 bounding boxes for pdf.js overlays."""
    doc = fitz.open(str(pdf_path))
    blocks: list[ExtractedBlock] = []
    engine_used = "pymupdf"

    try:
        for page_idx, page in enumerate(doc, start=1):
            rect = page.rect
            pw = max(1.0, rect.width)
            ph = max(1.0, rect.height)
            raw_blocks = page.get_text("blocks")
            extracted_on_page = 0

            for b_idx, rb in enumerate(raw_blocks):
                x0, y0, x1, y1, text, _bno, btype = rb
                if btype != 0:
                    continue
                cleaned = " ".join((text or "").split())
                if len(cleaned) < 18:
                    continue
                blocks.append(
                    ExtractedBlock(
                        block_id=f"p{page_idx}_b{b_idx}",
                        page=page_idx,
                        text=cleaned,
                        bbox=BoundingBox(
                            x0=round(max(0.0, min(1.0, x0 / pw)), 4),
                            y0=round(max(0.0, min(1.0, y0 / ph)), 4),
                            x1=round(max(0.0, min(1.0, x1 / pw)), 4),
                            y1=round(max(0.0, min(1.0, y1 / ph)), 4),
                        ),
                    )
                )
                extracted_on_page += 1

            # Fallback to local Tesseract OCR for scanned image-only pages
            if extracted_on_page == 0 and shutil.which("tesseract"):
                pix = page.get_pixmap(dpi=200)
                img_path = pdf_path.parent / f"{review_id}_p{page_idx}.png"
                pix.save(str(img_path))
                try:
                    out = subprocess.check_output(
                        ["tesseract", str(img_path), "stdout"],
                        stderr=subprocess.DEVNULL,
                        text=True,
                        timeout=30,
                    ).strip()
                    if out:
                        engine_used = "pymupdf+tesseract"
                        blocks.append(
                            ExtractedBlock(
                                block_id=f"p{page_idx}_ocr",
                                page=page_idx,
                                text=" ".join(out.split())[:3000],
                                bbox=BoundingBox(x0=0.06, y0=0.08, x1=0.94, y1=0.90),
                            )
                        )
                finally:
                    img_path.unlink(missing_ok=True)
    finally:
        page_count = len(doc)
        doc.close()

    return ExtractedDocument(
        review_id=review_id,
        page_count=page_count,
        engine=engine_used,
        blocks=blocks,
    )
