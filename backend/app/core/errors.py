"""Translate database errors into HTTP errors.

Our SQL functions (migrations 0002–0005) raise stable, machine-readable
messages (e.g. `already_member`); unique indexes and foreign keys are
recognised by name. Anything unrecognised is re-raised unchanged and becomes
a 500 — never silently swallowed.
"""

from fastapi import HTTPException, status
from sqlalchemy.exc import DBAPIError

# Matched against the database error text, in this order.
_KNOWN = {
    "not_authenticated": (status.HTTP_401_UNAUTHORIZED, "Not signed in"),
    "forbidden": (status.HTTP_403_FORBIDDEN, "Only the business owner can do this"),
    "user_not_found": (status.HTTP_404_NOT_FOUND, "No account with that email has signed up yet"),
    "already_member": (status.HTTP_409_CONFLICT, "This account already belongs to a business"),
    "cannot_change_owner": (status.HTTP_409_CONFLICT, "The owner's membership cannot be changed"),
    "product_not_found": (status.HTTP_404_NOT_FOUND, "Product not found"),
    "product_inactive": (status.HTTP_409_CONFLICT, "This product is deactivated; reactivate it first"),
    "stock_not_tracked": (status.HTTP_409_CONFLICT, "Stock is not tracked for this product"),
    "invalid_movement": (status.HTTP_422_UNPROCESSABLE_CONTENT, "That stock change isn't valid"),
    "ledger_append_only": (status.HTTP_409_CONFLICT, "Records can't be changed; record a correction instead"),
    "business_not_found": (status.HTTP_404_NOT_FOUND, "Business not found"),
    "transaction_not_found": (status.HTTP_404_NOT_FOUND, "Transaction not found"),
    "already_voided": (status.HTTP_409_CONFLICT, "This transaction is already voided"),
    "price_required": (status.HTTP_422_UNPROCESSABLE_CONTENT, "This product has no price; enter one"),
    "invalid_transaction": (status.HTTP_422_UNPROCESSABLE_CONTENT, "That transaction isn't valid"),
    "bill_not_found": (status.HTTP_404_NOT_FOUND, "Bill not found"),
    "already_billed": (status.HTTP_409_CONFLICT, "This sale already has a bill"),
    "already_cancelled": (status.HTTP_409_CONFLICT, "This bill is already cancelled"),
    "transaction_voided": (status.HTTP_409_CONFLICT, "This sale is voided, so it can't be billed"),
    "pan_required": (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "Add your business PAN number in Settings before issuing bills",
    ),
    "calendar_out_of_range": (status.HTTP_422_UNPROCESSABLE_CONTENT, "Today's date is outside the app's calendar"),
    "invalid_bill": (status.HTTP_422_UNPROCESSABLE_CONTENT, "That bill isn't valid"),
    "customer_not_found": (status.HTTP_404_NOT_FOUND, "Customer not found"),
    "credit_entry_not_found": (status.HTTP_404_NOT_FOUND, "Credit entry not found"),
    "invalid_customer": (status.HTTP_422_UNPROCESSABLE_CONTENT, "Those customer details aren't valid"),
    "invalid_credit": (status.HTTP_422_UNPROCESSABLE_CONTENT, "That credit entry isn't valid"),
    "exceeds_balance": (status.HTTP_422_UNPROCESSABLE_CONTENT, "This payment is more than the customer owes"),
    "void_the_sale": (
        status.HTTP_409_CONFLICT, "This credit came from a sale; void the sale instead",
    ),
    "invalid_payment": (status.HTTP_422_UNPROCESSABLE_CONTENT, "That payment isn't valid"),
    "paid_exceeds_total": (status.HTTP_422_UNPROCESSABLE_CONTENT, "The amount paid is more than the purchase total"),
    "nothing_due": (status.HTTP_409_CONFLICT, "Nothing is left to pay on this purchase"),
    "exceeds_due": (status.HTTP_422_UNPROCESSABLE_CONTENT, "This payment is more than what is left to pay"),
    "action_already_decided": (status.HTTP_409_CONFLICT, "This request was already confirmed or cancelled"),
    "idempotency_conflict": (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "This Idempotency-Key was already used for a different request",
    ),
}

# Constraint / index name → (status, code, message).
_CONSTRAINTS = {
    "products_active_name_idx": (
        status.HTTP_409_CONFLICT, "duplicate_name", "An active product with this name already exists",
    ),
    "product_categories_name_idx": (
        status.HTTP_409_CONFLICT, "duplicate_name", "A category with this name already exists",
    ),
    "customers_name_idx": (
        status.HTTP_409_CONFLICT, "duplicate_name", "A customer with this name already exists",
    ),
    "products_business_id_category_id_fkey": (
        status.HTTP_422_UNPROCESSABLE_CONTENT, "category_not_found", "Category not found",
    ),
}


def http_error_from_db(exc: DBAPIError) -> HTTPException | None:
    message = str(exc.orig)
    for name, (http_status, code, detail) in _CONSTRAINTS.items():
        if name in message:
            return HTTPException(http_status, detail={"code": code, "message": detail})
    for code, (http_status, detail) in _KNOWN.items():
        if code in message:
            return HTTPException(http_status, detail={"code": code, "message": detail})
    return None
