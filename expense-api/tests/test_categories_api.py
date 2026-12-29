"""Admins add, rename and delete the shared categories; members only read them."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth import Principal, require_user
from app.main import app


def _cleanup(db):
    with db.begin() as conn:
        conn.execute(text("DELETE FROM ledger.merchant_memory WHERE category_id IN "
                          "(SELECT id FROM ledger.categories WHERE name_en LIKE 'TEST %')"))
        conn.execute(text("DELETE FROM ledger.categories WHERE name_en LIKE 'TEST %' AND parent_id IS NOT NULL"))
        conn.execute(text("DELETE FROM ledger.categories WHERE name_en LIKE 'TEST %'"))


@pytest.fixture
def api(db, monkeypatch):
    monkeypatch.setattr("app.routers.categories.get_engine", lambda: db)
    monkeypatch.setattr("app.main.get_engine", lambda: db)
    _cleanup(db)
    yield TestClient(app)
    _cleanup(db)


def cat(db, name_en):
    with db.connect() as conn:
        return conn.execute(text("SELECT id FROM ledger.categories WHERE name_en = :n"), {"n": name_en}).scalar()


def test_add_rename_and_delete(api, db):
    top = api.post("/categories", json={"name_th": "สัตว์เลี้ยง", "name_en": "TEST Pets"})
    assert top.status_code == 201, top.text
    top = top.json()
    assert (top["parent_id"], top["kind"]) == (None, "expense")
    child = api.post("/categories", json={"parent_id": top["id"], "name_th": "อาหารแมว", "name_en": "TEST Cat food",
                                          "kind": "income"}).json()
    assert child["kind"] == "expense"   # a child takes its parent's kind
    assert api.post("/categories", json={"parent_id": top["id"], "name_th": "อาหารแมว ",
                                         "name_en": "TEST dup"}).status_code == 409
    assert api.post("/categories", json={"parent_id": child["id"], "name_th": "x",
                                         "name_en": "TEST deep"}).status_code == 422   # two levels only
    assert {c["id"] for c in api.get("/categories").json()} >= {top["id"], child["id"]}

    r = api.patch(f"/categories/{child['id']}", json={"name_th": "อาหารสัตว์"}).json()
    assert (r["name_th"], r["name_en"]) == ("อาหารสัตว์", "TEST Cat food")   # name_en never changes

    assert api.delete(f"/categories/{top['id']}").status_code == 409   # has a subcategory
    assert api.delete(f"/categories/{child['id']}").status_code == 204
    assert api.delete(f"/categories/{top['id']}").status_code == 204


def test_used_categories_are_kept(api, db):
    top = api.post("/categories", json={"name_th": "ทดสอบ", "name_en": "TEST used"}).json()
    with db.begin() as conn:
        conn.execute(text("INSERT INTO ledger.merchant_memory (user_id, merchant_key, category_id, action) "
                          "VALUES (1, 'test-used', :c, 'category')"), {"c": top["id"]})
    assert api.delete(f"/categories/{top['id']}").status_code == 409
    # it would stop being a leaf with a rule on it
    assert api.post("/categories", json={"parent_id": top["id"], "name_th": "ย่อย",
                                         "name_en": "TEST sub"}).status_code == 409
    assert api.delete(f"/categories/{cat(db, 'Uncategorized')}").status_code == 409


def test_members_only_read(api):
    app.dependency_overrides[require_user] = lambda: Principal(user_id=1, email="m@example.com", role="member",
                                                               via="session")
    assert api.get("/categories").status_code == 200
    assert api.post("/categories", json={"name_th": "x", "name_en": "TEST x"}).status_code == 403
    assert api.patch("/categories/1", json={"name_th": "x"}).status_code == 403
    assert api.delete("/categories/1").status_code == 403
