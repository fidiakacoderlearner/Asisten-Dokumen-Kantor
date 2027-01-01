"""Permission logic (docs/SECURITY.md + docs/DATABASE.md).
All functions are pure and can be tested at the permission-function level.
No upload or chat endpoints are built yet."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from sqlalchemy import select
from uuid import UUID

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


def parse_idr_total(raw: str | None) -> Decimal | None:
    """Deterministic parsing of an IDR total string.
    Examples:
        "Rp150.000,00" -> 150000
        "Rp15.000.000" -> 15000000
        "15000000.00" -> 15000000
        "18500000.0" -> 18500000
        "10000000.50" -> 10000000.50
        "1500.5" -> 1500.5
        "150.000" -> 150000
        "Rp150.000,00" -> 150000
        "15,000,000" -> 15000000
    Ambiguous, negative or malformed values return None.
    """
    if raw is None:
        return None
    s = raw.strip().upper().replace("RP", "").replace("IDR", "").replace(" ", "")
    if not s:
        return None
    if s.startswith("-"):
        return None

    comma_idx = s.rfind(",")
    dot_idx = s.rfind(".")

    if comma_idx != -1 and dot_idx != -1:
        # Both separators present: the last one is the decimal separator.
        if comma_idx > dot_idx:
            # Comma is decimal separator, dot is thousands (e.g. "150.000,00").
            s = s.replace(".", "").replace(",", ".")
        else:
            # Dot is decimal separator, comma is thousands (e.g. "15,000,000.50").
            s = s.replace(",", "")
    elif comma_idx != -1:
        # Only commas.
        if s.count(",") > 1:
            # Multiple commas -> thousands separators.
            s = s.replace(",", "")
        else:
            parts = s.split(",")
            if len(parts[1]) == 3 and len(parts[0]) <= 3:
                # Likely thousands grouping like "150,000".
                s = s.replace(",", "")
            elif len(parts[1]) <= 2:
                # Decimal comma like "150,50".
                s = s.replace(",", ".")
            else:
                # Ambiguous.
                return None
    elif dot_idx != -1:
        # Only dots.
        if s.count(".") > 1:
            # Multiple dots -> thousands separators.
            s = s.replace(".", "")
        else:
            parts = s.split(".")
            if len(parts[1]) == 3 and len(parts[0]) <= 3:
                # Thousands grouping like "150.000".
                s = s.replace(".", "")
            elif len(parts[1]) <= 2:
                # Decimal dot like "1500.50" / "18500000.0".
                pass
            else:
                # Ambiguous (e.g. "150.0000").
                return None
    else:
        # No separators.
        pass

    if not s.isdigit():
        try:
            value = Decimal(s)
        except Exception:
            return None
        else:
            return value
    else:
        return Decimal(s)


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
