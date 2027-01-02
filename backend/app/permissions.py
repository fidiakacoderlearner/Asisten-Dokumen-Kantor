"""Permission logic (docs/SECURITY.md + docs/DATABASE.md).
All functions are pure and can be tested at the permission-function level.
No upload or chat endpoints are built yet."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from sqlalchemy import select
from uuid import UUID

# Regex components used by parse_idr_total
_IDR_PREFIX = r"(?:rp\.?|idr)\s*"
_DOT_GROUPED = r"\d{1,3}(?:\.\d{3})+"
_COMMA_GROUPED = r"\d{1,3}(?:,\d{3})+"

# Full-match allowlist for IDR money totals.
# Each entry is a compiled pattern. group indices:
#   whole = group 1, fraction = group 2 (may be None).
# Pattern 0: prefix + dot-grouped thousands + optional comma fraction or "-,"
# Pattern 1: prefix + comma-grouped thousands
# Pattern 2: prefix + plain digits + optional dot decimal (1-2 fraction digits)
# Pattern 3: prefix + plain digits + comma decimal
# Pattern 4: without prefix + dot-grouped thousands (no decimal)
# Pattern 5: without prefix + comma-grouped thousands (no decimal)
# Pattern 6: without prefix + plain digits + optional dot decimal (1-2 fraction digits)
# Pattern 7: without prefix + plain digits + comma decimal
_IDR_FORMATS = [
    re.compile(rf"^{_IDR_PREFIX}({_DOT_GROUPED})(?:,(\d{{1,2}})|,-)?$", re.IGNORECASE),
    re.compile(rf"^{_IDR_PREFIX}({_COMMA_GROUPED})$", re.IGNORECASE),
    re.compile(rf"^{_IDR_PREFIX}(\d+)(?:\.(\d{{1,2}}))?$", re.IGNORECASE),
    re.compile(rf"^{_IDR_PREFIX}(\d+),(\d{{1,2}})$", re.IGNORECASE),
    re.compile(rf"^({_DOT_GROUPED})$", re.IGNORECASE),
    re.compile(rf"^({_COMMA_GROUPED})$", re.IGNORECASE),
    re.compile(r"^(\d+)(?:\.(\d{1,2}))?$"),
    re.compile(r"^(\d+),(\d{1,2})$"),
]


def parse_idr_total(raw: str | None) -> Decimal | None:
    """Deterministic full-match parser for IDR money totals.

    Accepts full-match formats such as:
        "Rp 18.500.000,-" -> 18500000
        "Rp150.000,00"    -> 150000
        "150.000"         -> 150000
        "15,000,000"      -> 15000000
        "18500000.0"      -> 18500000
        "10000000.50"     -> 10000000.50
    Refuses malformed/ambiguous values ("1e9", "15.00.000", "NaN",
    "Infinity", negatives). Money amounts are never rounded;
    fractional parts are kept exactly as written.
    """
    if raw is None or not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None

    # Indexing with safe group access
    for idx, pattern in enumerate(_IDR_FORMATS):
        m = pattern.fullmatch(s)
        if m is None:
            continue

        whole = m.group(1)
        # Check if the group exists before accessing it
        fraction = m.group(2) if len(m.groups()) >= 2 else None

        # --- Normalise the whole part based on pattern type ---
        if idx == 0:  # prefix + dot-grouped thousands -> remove dots
            whole = whole.replace(".", "")
        elif idx == 1:  # prefix + comma-grouped thousands -> remove commas
            whole = whole.replace(",", "")
        elif idx == 4:  # without prefix: dot-grouped thousands -> remove dots
            whole = whole.replace(".", "")
        elif idx == 5:  # without prefix: comma-grouped thousands -> remove commas
            whole = whole.replace(",", "")
        # idx 2,3,6,7: plain digits; no grouping separators to remove

        # --- Handle fraction ---
        if fraction is not None:
            if len(fraction) > 2:
                # More than 2 digits after separator -> treat as ambiguous/thousands, skip
                continue
            # Fraction is decimal part (1-2 digits)
            normalized = f"{whole}.{fraction}"
            try:
                return Decimal(normalized)
            except InvalidOperation:
                return None
        else:
            # No fraction -> integer value
            try:
                return Decimal(whole)
            except InvalidOperation:
                return None

    return None


# Constants from docs/DECISIONS.md & docs/SECURITY.md
PAYMENT_APPROVAL_THRESHOLD_IDR = Decimal("10000000")  # IDR 10,000,000
ALL_ROLES = ("admin", "finance_manager", "employee")

# Which categories an employee may view (per Business Rules § Roles)
ROLE_DOCUMENT_CATEGORIES = {
    "admin": {"letter", "invoice", "contract", "policy", "minutes"},
    "finance_manager": {"invoice", "contract", "policy"},
    "employee": {"policy"},
}


class PermissionDenied(Exception):
    """Raised when a user lacks the required role for a given action."""


def can_ask_policies(role: str) -> bool:
    """Can *role* ask about policies and SOPs? (all roles yes)."""
    return role in ALL_ROLES


def can_upload_document(role: str) -> bool:
    """Only admin can upload documents."""
    return role == "admin"


def can_view_documents(role: str, category: str) -> bool:
    """Can *role* view documents of *category*? (see ROLE_DOCUMENT_CATEGORIES)."""
    allowed = ROLE_DOCUMENT_CATEGORIES.get(role, set())
    return category in allowed


def can_view_letters_and_minutes(role: str) -> bool:
    """Admin can read letters and meeting minutes."""
    return role == "admin"


def can_view_invoices_and_contracts(role: str) -> bool:
    """Admin and finance_manager can view invoices and contracts."""
    return role in ("admin", "finance_manager")


def can_confirm_regular_draft(role: str) -> bool:
    """Only admin can confirm regular drafts (reply/task/reminder/routing)."""
    return role == "admin"


def can_view_logs(role: str) -> bool:
    """Only admin can view logs and costs."""
    return role == "admin"


def authorize_confirm_draft(
    role: str,
    document_id: str | None,
    document_category: str,
    extracted_fields: dict[str, str],
) -> None:
    """
    Enforce payment rules for an invoice-linked draft.

    - No ``document_id`` → regular draft → only admin may confirm.
    - Document exists but category ≠ 'invoice' → regular draft → only admin may confirm.
    - Category == 'invoice':
        * total must be present and parseable;
        * currency must be exactly 'IDR';
        * total > 10,000,000 → only finance_manager may confirm (approve/reject).
        * total ≤ 10,000,000 → only admin may confirm.
    Raises PermissionDenied / ValueError appropriately.
    """
    if document_id is None or document_category != "invoice":
        if can_confirm_regular_draft(role):
            return  # regular draft, admin allowed
        raise PermissionDenied(
            f"Draft {document_id} tidak memiliki document_id atau kategori bukan invoice. Hanya admin yang boleh mengonfirmasi draf reguler."
        )

    total_raw = extracted_fields.get("total")
    currency_raw = extracted_fields.get("currency")

    total = parse_idr_total(total_raw)
    currency = currency_raw.strip() if currency_raw else ""

    if total is None or currency is None or currency.strip().upper() != "IDR":
        raise PermissionDenied(
            "Total invoice tidak terbaca atau tidak ada, dan currency tidak 'IDR'. Draf akan ditolak."
        )

    total_value = Decimal(str(total))

    if total_value > PAYMENT_APPROVAL_THRESHOLD_IDR:
        if role != "finance_manager":
            raise PermissionDenied(
                f"Pembayaran Rp {total_value:,} lebih dari 10,000,000 hanya finance_manager boleh approve/reject."
            )
    else:
        if role != "admin":
            raise PermissionDenied(
                f"Untuk invoice dengan total Rp {total_value:,} ≤ 10,000,000 hanya admin boleh confirm."
            )