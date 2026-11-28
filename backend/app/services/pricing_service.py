from decimal import Decimal, ROUND_HALF_UP
from typing import List

from fastapi import HTTPException, status

from app.models.enums import ColorMode, DuplexMode, PaperSize
from app.models.shop import Shop, ShopPricing
from app.schemas.customer import PriceBreakdownResponse
from app.services.pdf_service import parse_page_range


def _q(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _format_pages_preview(pages: List[int]) -> str:
    if len(pages) <= 10:
        return ", ".join(str(p) for p in pages)
    head = ", ".join(str(p) for p in pages[:5])
    tail = ", ".join(str(p) for p in pages[-3:])
    return f"{head}, ..., {tail} ({len(pages)} pages)"


def calculate_item_price(
    *,
    upload_id,
    shop: Shop,
    pricing: ShopPricing,
    total_pdf_pages: int,
    page_range_spec: str,
    color_mode: ColorMode,
    duplex_mode: DuplexMode,
    paper_size: PaperSize,
    copies: int,
) -> tuple[PriceBreakdownResponse, int]:
    """
    Validate print options against shop capabilities and compute authoritative price breakdown.
    Returns (PriceBreakdownResponse, selected_page_count).
    """
    if not shop.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This shop is currently inactive and not accepting print orders.",
        )
    if color_mode == ColorMode.COLOR and not shop.supports_color:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This shop does not support color printing.",
        )
    if duplex_mode == DuplexMode.DOUBLE and not shop.supports_duplex:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This shop does not support double-sided printing.",
        )
    if paper_size == PaperSize.A3 and not shop.supports_a3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This shop's printer does not support A3 paper size.",
        )
    if copies < 1 or copies > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Copies must be between 1 and 100.",
        )

    selected_pages = parse_page_range(page_range_spec, total_pdf_pages)
    selected_count = len(selected_pages)

    base_rate = pricing.color_per_page if color_mode == ColorMode.COLOR else pricing.bw_per_page
    paper_surcharge = (
        pricing.a3_surcharge_per_page if paper_size == PaperSize.A3 else pricing.a4_surcharge_per_page
    )
    effective_page_rate = _q(base_rate + paper_surcharge)

    total_printed_faces = Decimal(selected_count * copies)
    pages_subtotal = _q(effective_page_rate * total_printed_faces)

    duplex_or_sided_fee = _q(
        pricing.double_sided_fee if duplex_mode == DuplexMode.DOUBLE else pricing.single_sided_fee
    )
    copy_handling_fee = _q(pricing.copy_handling_fee * Decimal(copies))

    raw_total = _q(pages_subtotal + duplex_or_sided_fee + copy_handling_fee)
    min_order = _q(pricing.minimum_order_amount)
    minimum_adjustment = _q(max(Decimal("0.00"), min_order - raw_total))
    final_amount = _q(raw_total + minimum_adjustment)

    breakdown = PriceBreakdownResponse(
        upload_id=upload_id,
        shop_code=shop.shop_code,
        total_pdf_pages=total_pdf_pages,
        selected_page_count=selected_count,
        selected_pages_preview=_format_pages_preview(selected_pages),
        copies=copies,
        color_mode=color_mode,
        duplex_mode=duplex_mode,
        paper_size=paper_size,
        currency=pricing.currency,
        base_rate_per_page=_q(base_rate),
        paper_surcharge_per_page=_q(paper_surcharge),
        effective_page_rate=effective_page_rate,
        pages_subtotal=pages_subtotal,
        duplex_or_sided_fee=duplex_or_sided_fee,
        copy_handling_fee=copy_handling_fee,
        minimum_adjustment=minimum_adjustment,
        final_amount=final_amount,
    )
    return breakdown, selected_count
