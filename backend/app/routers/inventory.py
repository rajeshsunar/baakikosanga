"""Categories, products, stock and the dashboard — all scoped to one business.

Reads are open to every member; changes are owner-only (Q4/Q18).
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.security import CurrentUser
from app.database.dependencies import UserDB
from app.schemas.inventory import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    DashboardOut,
    MovementOut,
    ProductCreate,
    ProductDeleteOut,
    ProductOut,
    ProductStatus,
    ProductUpdate,
    StockChange,
)
from app.services import inventory

router = APIRouter(prefix="/businesses/{business_id}", tags=["inventory"])


@router.get("/dashboard", response_model=DashboardOut)
async def read_dashboard(business_id: uuid.UUID, user: CurrentUser, db: UserDB) -> DashboardOut:
    return await inventory.dashboard(db, user, business_id)


# ── categories ──────────────────────────────────────────────────────


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(business_id: uuid.UUID, user: CurrentUser, db: UserDB) -> list[CategoryOut]:
    return await inventory.list_categories(db, user, business_id)


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(business_id: uuid.UUID, data: CategoryCreate, user: CurrentUser, db: UserDB) -> CategoryOut:
    return await inventory.create_category(db, user, business_id, data)


@router.patch("/categories/{category_id}", response_model=CategoryOut)
async def update_category(
    business_id: uuid.UUID, category_id: uuid.UUID, data: CategoryUpdate, user: CurrentUser, db: UserDB
) -> CategoryOut:
    return await inventory.update_category(db, user, business_id, category_id, data)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(business_id: uuid.UUID, category_id: uuid.UUID, user: CurrentUser, db: UserDB) -> None:
    """Products in it become uncategorised; nothing else is deleted."""
    await inventory.delete_category(db, user, business_id, category_id)


# ── products ────────────────────────────────────────────────────────


@router.get("/products", response_model=list[ProductOut])
async def list_products(
    business_id: uuid.UUID,
    user: CurrentUser,
    db: UserDB,
    q: Annotated[str | None, Query(max_length=100, description="Search name, Nepali name and aliases")] = None,
    category_id: uuid.UUID | None = None,
    status_filter: Annotated[ProductStatus, Query(alias="status")] = "active",
    low_stock: bool = False,
) -> list[ProductOut]:
    return await inventory.list_products(
        db, user, business_id, q=q, category_id=category_id, product_status=status_filter, low_stock=low_stock
    )


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(business_id: uuid.UUID, data: ProductCreate, user: CurrentUser, db: UserDB) -> ProductOut:
    return await inventory.create_product(db, user, business_id, data)


@router.get("/products/{product_id}", response_model=ProductOut)
async def read_product(business_id: uuid.UUID, product_id: uuid.UUID, user: CurrentUser, db: UserDB) -> ProductOut:
    return await inventory.get_product(db, user, business_id, product_id)


@router.patch("/products/{product_id}", response_model=ProductOut)
async def update_product(
    business_id: uuid.UUID, product_id: uuid.UUID, data: ProductUpdate, user: CurrentUser, db: UserDB
) -> ProductOut:
    """Edit details, or set is_active to deactivate / reactivate."""
    return await inventory.update_product(db, user, business_id, product_id, data)


@router.delete("/products/{product_id}", response_model=ProductDeleteOut)
async def delete_product(
    business_id: uuid.UUID, product_id: uuid.UUID, user: CurrentUser, db: UserDB
) -> ProductDeleteOut:
    """Deletes a product with no stock history; otherwise deactivates it."""
    return await inventory.delete_product(db, user, business_id, product_id)


# ── stock ───────────────────────────────────────────────────────────


@router.post("/products/{product_id}/stock", response_model=ProductOut)
async def change_stock(
    business_id: uuid.UUID, product_id: uuid.UUID, data: StockChange, user: CurrentUser, db: UserDB
) -> ProductOut:
    """Stock in, stock out, or a shelf count. Returns the updated product.
    Stock may go below zero (Q7); the app warns before sending."""
    return await inventory.change_stock(db, user, business_id, product_id, data)


@router.get("/products/{product_id}/movements", response_model=list[MovementOut])
async def list_movements(
    business_id: uuid.UUID,
    product_id: uuid.UUID,
    user: CurrentUser,
    db: UserDB,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before: datetime | None = None,
) -> list[MovementOut]:
    return await inventory.list_movements(db, user, business_id, product_id, limit=limit, before=before)
