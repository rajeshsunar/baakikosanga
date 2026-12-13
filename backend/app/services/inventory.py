"""Categories, products and stock — business rules for Phase 3.

Same layering as services/identity.py: the session already runs as the
signed-in user, so RLS applies underneath; the role checks here are the first
wall. Stock quantities are only ever changed by the database functions
record_stock_movement() / set_stock_count().
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, NoReturn

from fastapi import HTTPException, status
from sqlalchemy import Select, and_, case, delete, exists, func, insert, or_, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import http_error_from_db
from app.core.security import AuthenticatedUser
from app.models import Business, Inventory, Product, ProductCategory, StockMovement, TransactionItem, User
from app.schemas.identity import Role
from app.schemas.inventory import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    CreatedVia,
    MovementOut,
    ProductCreate,
    ProductDeleteOut,
    ProductOut,
    ProductStatus,
    ProductUpdate,
    StockChange,
    StockSummary,
)
from app.services.identity import audit_log, get_role, require_owner


def _raise_mapped(exc: DBAPIError) -> NoReturn:
    mapped = http_error_from_db(exc)
    if mapped is None:
        raise exc
    raise mapped from None


# ── categories ──────────────────────────────────────────────────────


async def list_categories(db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID) -> list[CategoryOut]:
    await get_role(db, user, business_id)
    rows = await db.scalars(
        select(ProductCategory)
        .where(ProductCategory.business_id == business_id)
        .order_by(ProductCategory.sort_order, func.lower(ProductCategory.name))
    )
    return [CategoryOut.model_validate(row) for row in rows]


async def create_category(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, data: CategoryCreate
) -> CategoryOut:
    require_owner(await get_role(db, user, business_id))
    try:
        row = (
            await db.execute(
                insert(ProductCategory).values(business_id=business_id, **data.model_dump()).returning(ProductCategory)
            )
        ).scalar_one()
    except IntegrityError as exc:
        _raise_mapped(exc)
    return CategoryOut.model_validate(row)


async def _get_category(db: AsyncSession, business_id: uuid.UUID, category_id: uuid.UUID) -> ProductCategory:
    row = await db.scalar(
        select(ProductCategory)
        .where(ProductCategory.business_id == business_id, ProductCategory.id == category_id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    return row


async def update_category(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, category_id: uuid.UUID, data: CategoryUpdate
) -> CategoryOut:
    require_owner(await get_role(db, user, business_id))
    await _get_category(db, business_id, category_id)
    changes = data.model_dump(exclude_unset=True)
    if changes:
        try:
            await db.execute(
                update(ProductCategory)
                .where(ProductCategory.business_id == business_id, ProductCategory.id == category_id)
                .values(**changes)
            )
        except IntegrityError as exc:
            _raise_mapped(exc)
    return CategoryOut.model_validate(await _get_category(db, business_id, category_id))


async def delete_category(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, category_id: uuid.UUID
) -> None:
    """Products in the category stay; they just become uncategorised."""
    require_owner(await get_role(db, user, business_id))
    await _get_category(db, business_id, category_id)
    await db.execute(
        delete(ProductCategory).where(ProductCategory.business_id == business_id, ProductCategory.id == category_id)
    )


# ── products ────────────────────────────────────────────────────────


def _product_query(business_id: uuid.UUID) -> Select[Any]:
    threshold = func.coalesce(Product.low_stock_threshold, Business.default_low_stock_threshold)
    is_low = and_(Product.track_stock, Product.is_active, Inventory.quantity_on_hand <= threshold)
    return (
        select(
            Product,
            ProductCategory.name.label("category_name"),
            Inventory.quantity_on_hand,
            Inventory.last_movement_at,
            threshold.label("effective_threshold"),
            is_low.label("is_low"),
        )
        .join(Inventory, Inventory.product_id == Product.id)
        .join(Business, Business.id == Product.business_id)
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .where(Product.business_id == business_id)
    )


def _product_out(row: Any, role: Role) -> ProductOut:
    product: Product = row.Product
    return ProductOut(
        id=product.id,
        category_id=product.category_id,
        category_name=row.category_name,
        name=product.name,
        name_ne=product.name_ne,
        aliases=list(product.aliases or []),
        unit=product.unit,
        selling_price=product.selling_price,
        purchase_price=product.purchase_price if role == "owner" else None,
        low_stock_threshold=product.low_stock_threshold,
        effective_low_stock_threshold=row.effective_threshold,
        track_stock=product.track_stock,
        is_active=product.is_active,
        quantity_on_hand=row.quantity_on_hand,
        is_low_stock=bool(row.is_low),
        last_movement_at=row.last_movement_at,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def list_products(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    *,
    q: str | None = None,
    category_id: uuid.UUID | None = None,
    product_status: ProductStatus = "active",
    low_stock: bool = False,
) -> list[ProductOut]:
    role = await get_role(db, user, business_id)
    query = _product_query(business_id)

    if product_status != "all":
        query = query.where(Product.is_active.is_(product_status == "active"))
    if category_id is not None:
        query = query.where(Product.category_id == category_id)
    if low_stock:
        query = query.where(query.selected_columns.is_low)
    if q and (term := " ".join(q.split())):
        pattern = f"%{_escape_like(term)}%"
        query = query.where(
            or_(
                Product.name.ilike(pattern, escape="\\"),
                Product.name_ne.ilike(pattern, escape="\\"),
                func.array_to_string(Product.aliases, " ").ilike(pattern, escape="\\"),
            )
        )

    query = query.order_by(Product.is_active.desc(), func.lower(Product.name)).limit(1000)
    rows = await db.execute(query.execution_options(populate_existing=True))
    return [_product_out(row, role) for row in rows]


async def _load_product(db: AsyncSession, business_id: uuid.UUID, product_id: uuid.UUID, role: Role) -> ProductOut:
    row = (
        await db.execute(
            _product_query(business_id).where(Product.id == product_id).execution_options(populate_existing=True)
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "product_not_found", "message": "Product not found"})
    return _product_out(row, role)


async def get_product(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, product_id: uuid.UUID
) -> ProductOut:
    role = await get_role(db, user, business_id)
    return await _load_product(db, business_id, product_id, role)


async def _audit(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    action: str,
    entity_id: uuid.UUID,
    before: ProductOut | None,
    after: ProductOut | None,
    via: CreatedVia = "manual",
) -> None:
    await db.execute(
        insert(audit_log).values(
            business_id=business_id,
            actor_user_id=user.id,
            action=action,
            entity_type="product",
            entity_id=entity_id,
            before=before.model_dump(mode="json") if before else None,
            after=after.model_dump(mode="json") if after else None,
            channel=via,
        )
    )


async def create_product(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    data: ProductCreate,
    via: CreatedVia = "manual",
) -> ProductOut:
    require_owner(await get_role(db, user, business_id))
    values = data.model_dump(exclude={"opening_stock"})
    try:
        product_id = await db.scalar(insert(Product).values(business_id=business_id, **values).returning(Product.id))
        if data.opening_stock > 0:
            await _record_movement(db, product_id, data.opening_stock, "opening", data.purchase_price, None, via)
    except DBAPIError as exc:
        _raise_mapped(exc)

    created = await _load_product(db, business_id, product_id, "owner")
    await _audit(db, user, business_id, "create", product_id, None, created, via)
    return created


async def update_product(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, product_id: uuid.UUID, data: ProductUpdate
) -> ProductOut:
    require_owner(await get_role(db, user, business_id))
    before = await _load_product(db, business_id, product_id, "owner")
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        return before
    try:
        await db.execute(
            update(Product).where(Product.business_id == business_id, Product.id == product_id).values(**changes)
        )
    except DBAPIError as exc:
        _raise_mapped(exc)
    after = await _load_product(db, business_id, product_id, "owner")
    await _audit(db, user, business_id, "update", product_id, before, after)
    return after


async def delete_product(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, product_id: uuid.UUID
) -> ProductDeleteOut:
    """Hard-delete only a product with no history (stock movements or sale /
    purchase lines); otherwise deactivate it (docs/01 §3)."""
    require_owner(await get_role(db, user, business_id))
    before = await _load_product(db, business_id, product_id, "owner")
    has_history = await db.scalar(
        select(
            or_(
                exists().where(StockMovement.business_id == business_id, StockMovement.product_id == product_id),
                exists().where(TransactionItem.business_id == business_id, TransactionItem.product_id == product_id),
            )
        )
    )
    if has_history:
        if before.is_active:
            await db.execute(
                update(Product).where(Product.business_id == business_id, Product.id == product_id).values(is_active=False)
            )
        after = await _load_product(db, business_id, product_id, "owner")
        await _audit(db, user, business_id, "deactivate", product_id, before, after)
        return ProductDeleteOut(result="deactivated", product=after)

    await db.execute(delete(Product).where(Product.business_id == business_id, Product.id == product_id))
    await _audit(db, user, business_id, "delete", product_id, before, None)
    return ProductDeleteOut(result="deleted", product=None)


# ── stock ───────────────────────────────────────────────────────────


async def _record_movement(
    db: AsyncSession,
    product_id: uuid.UUID,
    delta: Decimal,
    reason: str,
    unit_cost: Decimal | None,
    note: str | None,
    via: CreatedVia = "manual",
) -> Decimal:
    return await db.scalar(
        text("select public.record_stock_movement(:product_id, :delta, :reason, :unit_cost, :note, :via)"),
        {"product_id": product_id, "delta": delta, "reason": reason, "unit_cost": unit_cost, "note": note, "via": via},
    )


async def change_stock(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    data: StockChange,
    via: CreatedVia = "manual",
) -> ProductOut:
    require_owner(await get_role(db, user, business_id))
    # Confirms the product belongs to THIS business before touching stock.
    await _load_product(db, business_id, product_id, "owner")
    try:
        if data.action == "count":
            await db.scalar(
                text("select public.set_stock_count(:product_id, :counted, :note)"),
                {"product_id": product_id, "counted": data.quantity, "note": data.note},
            )
        else:
            delta = data.quantity if data.action == "in" else -data.quantity
            assert data.reason is not None  # filled in by StockChange validation
            await _record_movement(db, product_id, delta, data.reason, data.unit_cost, data.note, via)
    except DBAPIError as exc:
        _raise_mapped(exc)
    return await _load_product(db, business_id, product_id, "owner")


async def list_movements(
    db: AsyncSession,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    *,
    limit: int = 50,
    before: datetime | None = None,
) -> list[MovementOut]:
    """Newest first. Page with `before` = the last item's created_at."""
    role = await get_role(db, user, business_id)
    await _load_product(db, business_id, product_id, role)
    query = (
        select(StockMovement, User.full_name, User.email)
        .outerjoin(User, User.id == StockMovement.created_by)
        .where(StockMovement.business_id == business_id, StockMovement.product_id == product_id)
        .order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
        .limit(limit)
    )
    if before is not None:
        query = query.where(StockMovement.created_at < before)
    rows = await db.execute(query)
    return [
        MovementOut(
            id=movement.id,
            quantity_delta=movement.quantity_delta,
            reason=movement.reason,
            unit_cost=movement.unit_cost if role == "owner" else None,
            note=movement.note,
            created_via=movement.created_via,
            created_by_name=full_name or email,
            created_at=movement.created_at,
        )
        for movement, full_name, email in rows
    ]


# ── dashboard ───────────────────────────────────────────────────────


async def stock_summary(db: AsyncSession, business_id: uuid.UUID, role: Role) -> StockSummary:
    """Stock figures for the dashboard (the caller has already checked membership)."""
    base = _product_query(business_id).where(Product.is_active).subquery()
    tracked = base.c.track_stock
    qty = base.c.quantity_on_hand
    totals = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(base.c.is_low),
                func.count().filter(and_(tracked, qty <= 0)),
                func.coalesce(
                    func.sum(case((and_(tracked, qty > 0), func.round(qty * base.c.purchase_price, 2)), else_=None)),
                    0,
                ),
                func.count().filter(and_(tracked, qty > 0, base.c.purchase_price.is_(None))),
            ).select_from(base)
        )
    ).one()
    active, low_count, out_count, stock_value, unpriced = totals

    low_rows = await db.execute(
        _product_query(business_id)
        .where(Product.is_active, Product.track_stock)
        .where(
            Inventory.quantity_on_hand
            <= func.coalesce(Product.low_stock_threshold, Business.default_low_stock_threshold)
        )
        .order_by(Inventory.quantity_on_hand, func.lower(Product.name))
        .limit(5)
        .execution_options(populate_existing=True)
    )
    return StockSummary(
        active_products=active,
        low_stock_count=low_count,
        out_of_stock_count=out_count,
        stock_value=Decimal(stock_value).quantize(Decimal("0.01")) if role == "owner" else None,
        unpriced_products=unpriced,
        low_stock=[_product_out(row, role) for row in low_rows],
    )
