from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import List

import fitz
from PIL import Image


@dataclass(frozen=True)
class PreparedPdfPages:
    selected_pages: List[int]
    rendered_images: List[Image.Image]


def verify_pdf_file(pdf_path: Path, expected_sha256: str) -> int:
    """Validate downloaded PDF integrity (SHA-256 + %PDF- signature + PyMuPDF open)."""
    if not pdf_path.exists() or not pdf_path.is_file():
        raise FileNotFoundError(f"Downloaded PDF does not exist: {pdf_path}")

    raw = pdf_path.read_bytes()
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Downloaded file does not have a valid PDF signature.")

    actual_hash = hashlib.sha256(raw).hexdigest()
    if expected_sha256 and actual_hash.lower() != expected_sha256.lower():
        raise ValueError("Downloaded PDF checksum mismatch.")

    with fitz.open(pdf_path) as doc:
        if doc.is_encrypted:
            raise ValueError("Encrypted PDFs cannot be printed.")
        if doc.page_count < 1:
            raise ValueError("PDF has zero pages.")
        return doc.page_count


def parse_page_range(spec: str, total_pages: int) -> List[int]:
    cleaned = (spec or "ALL").strip()
    if cleaned.upper() == "ALL":
        return list(range(1, total_pages + 1))

    pages: set[int] = set()
    for part in [p.strip() for p in cleaned.split(",") if p.strip()]:
        if "-" in part:
            s_str, e_str = part.split("-", 1)
            s, e = int(s_str), int(e_str)
            if s < 1 or e < 1 or s > e or e > total_pages:
                raise ValueError(f"Invalid page range segment '{part}' for {total_pages} pages.")
            pages.update(range(s, e + 1))
        else:
            p = int(part)
            if p < 1 or p > total_pages:
                raise ValueError(f"Page {p} out of bounds for {total_pages} pages.")
            pages.add(p)

    if not pages:
        raise ValueError("No pages selected for printing.")
    return sorted(pages)


def render_pdf_pages(
    *,
    pdf_path: Path,
    page_range_spec: str,
    color_mode: str,
    dpi: int = 300,
) -> PreparedPdfPages:
    """Render selected 1-based PDF pages into PIL Images (RGB or Grayscale)."""
    with fitz.open(pdf_path) as doc:
        selected = parse_page_range(page_range_spec, doc.page_count)
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        colorspace = fitz.csGRAY if color_mode.upper() == "BW" else fitz.csRGB

        images: List[Image.Image] = []
        for page_num in selected:
            page = doc.load_page(page_num - 1)
            pix = page.get_pixmap(matrix=matrix, colorspace=colorspace, alpha=False)
            mode = "L" if color_mode.upper() == "BW" else "RGB"
            img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
            if mode == "L":
                img = img.convert("RGB")
            images.append(img)

    return PreparedPdfPages(selected_pages=selected, rendered_images=images)
