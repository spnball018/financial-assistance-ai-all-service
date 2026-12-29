"""Categories are shared by every user. Anyone signed in reads them (GET /categories in app/main.py);
admins add, rename, reorder and delete them here.

- A category is either top-level or a child of a top-level one (two levels, like the seeded tree).
- Only leaves take transactions and rules, so a child cannot be added under a category that already
  has transactions or rules of its own: move those first.
- name_en is set when the category is added and never changed: migrations and the code find
  categories by it (e.g. "Uncategorized").
- A category is deleted only while nothing uses it (no children, transactions or rules)."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.auth import Principal, require_admin
from app.db import get_engine

router = APIRouter(tags=["categories"])

UNCATEGORIZED_EN = "Uncategorized"
_COLS = "id, parent_id, name_th, name_en, kind, sort_order"


class CategoryIn(BaseModel):
    parent_id: Optional[int] = None
    name_th: str = Field(min_length=1, max_length=100)
    name_en: Optional[str] = Field(None, max_length=100)   # omitted: name_th
    kind: Literal["expense", "income"] = "expense"          # a child takes its parent's kind


class CategoryPatch(BaseModel):
    name_th: Optional[str] = Field(None, min_length=1, max_length=100)
    sort_order: Optional[int] = None


def _get(conn, category_id: int):
    c = conn.execute(text(f"SELECT {_COLS} FROM ledger.categories WHERE id = :id"), {"id": category_id}).first()
    if c is None:
        raise HTTPException(status_code=404, detail="not found")
    return c


def _used(conn, category_id: int) -> Optional[str]:
    """Why the category is in use, or None."""
    r = conn.execute(text("""
        SELECT EXISTS (SELECT 1 FROM ledger.categories WHERE parent_id = :id) AS children,
               EXISTS (SELECT 1 FROM ledger.transactions WHERE category_id = :id) AS txns,
               EXISTS (SELECT 1 FROM ledger.merchant_memory WHERE category_id = :id) AS rules"""),
        {"id": category_id}).first()
    if r.children:
        return "มีหมวดย่อย"
    if r.txns:
        return "มีรายการที่ใช้หมวดนี้"
    if r.rules:
        return "มีกฎหมวดหมู่ที่ใช้หมวดนี้"
    return None


def _name_taken(conn, parent_id: Optional[int], name_th: str, kind: str, skip: Optional[int] = None) -> bool:
    return bool(conn.execute(text("""
        SELECT EXISTS (SELECT 1 FROM ledger.categories
                       WHERE parent_id IS NOT DISTINCT FROM :p AND lower(name_th) = lower(:n) AND kind = :k
                         AND id IS DISTINCT FROM :skip)"""),
        {"p": parent_id, "n": name_th, "k": kind, "skip": skip}).scalar())


@router.post("/categories", status_code=201)
def add_category(body: CategoryIn, admin: Principal = Depends(require_admin)):
    name_th = body.name_th.strip()
    name_en = (body.name_en or "").strip() or name_th
    if not name_th:
        raise HTTPException(status_code=422, detail="name_th is required")
    with get_engine().begin() as conn:
        kind = body.kind
        if body.parent_id is not None:
            parent = _get(conn, body.parent_id)
            if parent.parent_id is not None:
                raise HTTPException(status_code=422, detail="a subcategory goes under a top-level category")
            kind = parent.kind
            # the parent stops being a leaf: whatever points at it would sit on a non-leaf
            used = _used(conn, parent.id)
            if used and used != "มีหมวดย่อย":
                raise HTTPException(status_code=409, detail=f"เพิ่มหมวดย่อยไม่ได้: หมวด {parent.name_th} {used} "
                                                            "ย้ายรายการ/กฎไปหมวดอื่นก่อน")
        if _name_taken(conn, body.parent_id, name_th, kind):
            raise HTTPException(status_code=409, detail=f"มีหมวด {name_th} อยู่แล้ว")
        order = conn.execute(text("SELECT COALESCE(max(sort_order), -1) + 1 FROM ledger.categories "
                                  "WHERE parent_id IS NOT DISTINCT FROM :p AND kind = :k"),
                             {"p": body.parent_id, "k": kind}).scalar()
        row = conn.execute(text(f"""
            INSERT INTO ledger.categories (parent_id, name_th, name_en, kind, sort_order)
            VALUES (:p, :th, :en, :k, :o) RETURNING {_COLS}"""),
            {"p": body.parent_id, "th": name_th, "en": name_en, "k": kind, "o": order}).first()
        return dict(row._mapping)


@router.patch("/categories/{category_id}")
def update_category(category_id: int, body: CategoryPatch, admin: Principal = Depends(require_admin)):
    with get_engine().begin() as conn:
        c = _get(conn, category_id)
        if body.name_th is not None:
            name_th = body.name_th.strip()
            if not name_th:
                raise HTTPException(status_code=422, detail="name_th is required")
            if _name_taken(conn, c.parent_id, name_th, c.kind, skip=c.id):
                raise HTTPException(status_code=409, detail=f"มีหมวด {name_th} อยู่แล้ว")
            conn.execute(text("UPDATE ledger.categories SET name_th = :n WHERE id = :id"), {"n": name_th, "id": c.id})
        if body.sort_order is not None:
            conn.execute(text("UPDATE ledger.categories SET sort_order = :o WHERE id = :id"),
                         {"o": body.sort_order, "id": c.id})
        return dict(_get(conn, c.id)._mapping)


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: int, admin: Principal = Depends(require_admin)):
    with get_engine().begin() as conn:
        c = _get(conn, category_id)
        if c.parent_id is None and c.name_en == UNCATEGORIZED_EN:
            raise HTTPException(status_code=409, detail="ลบหมวด ไม่ระบุหมวด ไม่ได้: ระบบใช้หมวดนี้")
        used = _used(conn, c.id)
        if used:
            raise HTTPException(status_code=409, detail=f"ลบหมวด {c.name_th} ไม่ได้: {used}")
        conn.execute(text("DELETE FROM ledger.categories WHERE id = :id"), {"id": c.id})
    return Response(status_code=204)
