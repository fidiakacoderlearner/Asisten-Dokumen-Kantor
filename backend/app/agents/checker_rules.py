import re
from typing import Any, Optional

from app.schemas.contracts import CodeCalculations, CheckerOutputPayload, DraftRef, SourceRef

MAGNITUDE_RE = re.compile(
    r"(?<![a-z])(?:ribu(?:an)?|rb|juta(?:an)?|jt|miliar(?:an)?|milyar|triliun|seribu|sejuta|thousand|million|billion)(?![a-z])",
    re.IGNORECASE,
)
PREFIX_RE = re.compile(r"(?<![a-z])(?:rp|idr)(?![a-z])", re.IGNORECASE)
AFTER_PREFIX_RE = re.compile(r"\s*[.:]?\s*-?\s*(?=\d)")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
MILLIONS_RE = re.compile(r"\d{1,3}(?:(?:\.\d{3}){2,}|(?:,\d{3}){2,})(?:[.,]\d+)?")
FORMATS = (
    re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?"),
    re.compile(r"(\d{1,3}(?:,\d{3})+)(?:\.(\d{1,2}))?"),
)


def validate_money(val: Any) -> int:
    """Reject non-int, bool, or negative values."""
    if isinstance(val, bool):
        raise ValueError("Boolean is not a valid money amount")
    if not isinstance(val, int):
        raise ValueError(f"Money must be integer, got {type(val)}")
    if val < 0:
        raise ValueError("Money amount cannot be negative")
    return val


def parse_number(token: str) -> Optional[int]:
    for pattern in FORMATS:
        match = pattern.fullmatch(token)
        if match:
            if match.group(2) and int(match.group(2)) != 0:
                return None
            return int(re.sub(r"[.,]", "", match.group(1)))
    return None


def extract_draft_amounts(text: str) -> Optional[list[int]]:
    """Return Rupiah amounts in the draft, or None to fail closed."""
    if MAGNITUDE_RE.search(text):
        return None

    prefixed = set()
    for prefix in PREFIX_RE.finditer(text):
        gap = AFTER_PREFIX_RE.match(text, prefix.end())
        if not gap:
            return None
        prefixed.add(gap.end())

    amounts = []
    for match in NUMBER_RE.finditer(text):
        token, rest = match.group(0), text[match.end():]
        is_money = (
            match.start() in prefixed
            or re.match(r"\s*rupiah", rest, re.IGNORECASE)
            or MILLIONS_RE.fullmatch(token)
        )
        if not is_money:
            continue
        value = parse_number(token)
        if value is None or re.match(r" \d{3}(?!\d)", rest):
            return None
        amounts.append(value)
    return amounts


def verify_checker_rules(
    draft: DraftRef,
    sources: list[SourceRef],
    code_calculations: Optional[CodeCalculations],
    page_texts: dict[str, dict[int, str]],
    payment_total: int,
    amount_for_limit: int,
    contract_limit: Optional[int],
    subtotal: Optional[int] = None,
    tax: Optional[int] = None,
) -> CheckerOutputPayload:
    reasons = []

    validate_money(payment_total)
    validate_money(amount_for_limit)
    if contract_limit is not None:
        validate_money(contract_limit)
    if subtotal is not None:
        validate_money(subtotal)
    if tax is not None:
        validate_money(tax)

    math_ok = True

    if subtotal is not None and tax is not None:
        if subtotal + tax != payment_total:
            math_ok = False
            reasons.append("Aritmetika invoice salah (subtotal + pajak != total).")

    if contract_limit is None:
        math_ok = False
        reasons.append("Kontrak tidak ditemukan, verifikasi limit tidak dapat dilakukan.")
    elif code_calculations is None:
        math_ok = False
        reasons.append("Hasil perhitungan kode (CodeCalculations) hilang.")
    else:
        expected_diff = amount_for_limit - contract_limit
        expected_exceeds = amount_for_limit > contract_limit
        expected_approval = payment_total > 10_000_000

        if (
            code_calculations.invoice_total != payment_total
            or code_calculations.contract_limit != contract_limit
            or code_calculations.difference != expected_diff
            or code_calculations.exceeds_contract != expected_exceeds
            or code_calculations.approval_threshold != 10_000_000
            or code_calculations.approval_required != expected_approval
        ):
            math_ok = False
            reasons.append("Hasil perhitungan kode tidak konsisten dengan input.")

    citation_ok = True
    if not sources:
        citation_ok = False
        reasons.append("Tidak ada sumber kutipan.")
    else:
        for src in sources:
            if not src.snippet.strip():
                citation_ok = False
                reasons.append(f"Snippet kosong pada dokumen {src.document_id}.")
                continue

            doc_pages = page_texts.get(src.document_id)
            if doc_pages is None:
                citation_ok = False
                reasons.append(f"Dokumen ID {src.document_id} tidak ditemukan.")
                continue

            page_content = doc_pages.get(src.page)
            if page_content is None:
                citation_ok = False
                reasons.append(f"Halaman {src.page} tidak ditemukan pada dokumen {src.document_id}.")
                continue

            norm_snippet = " ".join(src.snippet.split())
            norm_content = " ".join(page_content.split())
            if norm_snippet not in norm_content:
                citation_ok = False
                reasons.append(f"Snippet tidak ditemukan pada teks dokumen {src.document_id} hal {src.page}.")

    draft_ok = True
    valid_amounts = {payment_total, amount_for_limit, 10_000_000}
    if contract_limit is not None:
        valid_amounts.add(contract_limit)
        valid_amounts.add(abs(amount_for_limit - contract_limit))
    if subtotal is not None:
        valid_amounts.add(subtotal)
    if tax is not None:
        valid_amounts.add(tax)
    if subtotal is not None and tax is not None:
        valid_amounts.add(subtotal + tax)

    draft_amounts = extract_draft_amounts(draft.content)
    if draft_amounts is None:
        draft_ok = False
        reasons.append("Format angka tidak terbaca pada draf (kata magnitudo, desimal non-nol, atau prefix tanpa angka).")
    else:
        for amt in draft_amounts:
            if amt not in valid_amounts:
                draft_ok = False
                reasons.append(f"Angka {amt} di draf tidak terverifikasi.")
                break

    verified = math_ok and citation_ok and draft_ok

    return CheckerOutputPayload(
        verified=verified,
        citation_ok=citation_ok,
        math_ok=math_ok,
        approval_required=(payment_total > 10_000_000),
        reasoning=" ".join(reasons) if reasons else "Semua verifikasi berhasil.",
    )