from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import re
from typing import List
import uuid

import fitz  # PyMuPDF
from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

PDF_MAGIC = b"%PDF-"
UPLOAD_CHUNK_SIZE = 64 * 1024  # 64 KB streaming chunks
_PAGE_TOKEN_RE = re.compile(r"^\d+(-\d+)?$")


@dataclass(frozen=True)
class SavedPdfInfo:
    original_filename: str
    stored_filename: str
    storage_path: Path
    file_size_bytes: int
    sha256_hash: str
    total_pages: int
    expires_at: datetime


def sanitize_filename(name: str) -> str:
    base = Path(name or "document.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:200] or "document.pdf"


async def validate_and_store_pdf(upload: UploadFile) -> SavedPdfInfo:
    """Validate uploaded PDF in streaming chunks, inspect page count via PyMuPDF, and store safely."""
    settings = get_settings()
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    max_bytes = settings.max_pdf_size_bytes

    if upload.filename and not upload.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    reported_size = getattr(upload, "size", None)
    if isinstance(reported_size, int) and reported_size > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"PDF exceeds maximum allowed size of {settings.MAX_PDF_SIZE_MB} MB.",
        )

    stored_filename = f"{uuid.uuid4().hex}.pdf"
    temp_path = settings.uploads_dir / f"{stored_filename}.part"
    storage_path = settings.uploads_dir / stored_filename

    size = 0
    hasher = hashlib.sha256()
    header_buf = b""
    header_checked = False

    try:
        with temp_path.open("wb") as out_file:
            while True:
                chunk = await upload.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"PDF exceeds maximum allowed size of {settings.MAX_PDF_SIZE_MB} MB.",
                    )
                if not header_checked:
                    header_buf += chunk
                    if len(header_buf) >= len(PDF_MAGIC):
                        header_checked = True
                        if not header_buf.startswith(PDF_MAGIC):
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Invalid file signature. File is not a valid PDF.",
                            )
                out_file.write(chunk)
                hasher.update(chunk)

        if size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded PDF file is empty.",
            )
        if not header_buf.startswith(PDF_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file signature. File is not a valid PDF.",
            )

        try:
            with fitz.open(temp_path) as doc:
                if doc.is_encrypted:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Password-protected or encrypted PDFs are not supported.",
                    )
                total_pages = doc.page_count
                if total_pages < 1:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="PDF contains zero pages.",
                    )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Corrupted or unreadable PDF document.",
            ) from exc

        temp_path.replace(storage_path)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise

    sha256_hash = hasher.hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.FILE_RETENTION_HOURS)
    return SavedPdfInfo(
        original_filename=sanitize_filename(upload.filename or "document.pdf"),
        stored_filename=stored_filename,
        storage_path=storage_path,
        file_size_bytes=size,
        sha256_hash=sha256_hash,
        total_pages=total_pages,
        expires_at=expires_at,
    )


def parse_page_range(spec: str, total_pages: int) -> List[int]:
    """
    Parse and validate page range specification (1-indexed).
    Supports 'ALL' or comma-separated pages/ranges such as '1-3, 5, 8-10'.
    Returns sorted unique 1-based page numbers.
    """
    cleaned = (spec or "").strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page range cannot be empty.",
        )
    if cleaned.upper() == "ALL":
        return list(range(1, total_pages + 1))

    selected: set[int] = set()
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    if not parts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid page range format.",
        )

    for part in parts:
        if not _PAGE_TOKEN_RE.match(part):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid page range segment '{part}'. Use numbers or ranges like '1-3,5'.",
            )
        if "-" in part:
            start_str, end_str = part.split("-", 1)
            start, end = int(start_str), int(end_str)
            if start < 1 or end < 1 or start > end or end > total_pages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Page range '{part}' is out of bounds for {total_pages}-page document.",
                )
            selected.update(range(start, end + 1))
        else:
            page = int(part)
            if page < 1 or page > total_pages:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Page {page} is out of bounds for {total_pages}-page document.",
                )
            selected.add(page)

    if not selected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one page must be selected.",
        )
    return sorted(selected)
