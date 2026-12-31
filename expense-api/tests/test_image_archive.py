"""Images: full for 60 days, then shrunk onto the archive disk for 180 days, then deleted."""
import io
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image
from sqlalchemy import text

from receipts import archive, service as receipts
from receipts import storage
from ledger.transactions import NotFound
from wallets import service as wallets

NOW = datetime(2026, 12, 31, 3, 30, tzinfo=timezone.utc)


def png(w=3000, h=2000) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (w, h), (200, 30, 30)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def env(db, monkeypatch, tmp_path):
    full, arch = tmp_path / "full", tmp_path / "archive"
    full.mkdir()
    arch.mkdir()
    monkeypatch.setenv("RECEIPTS_DIR", str(full))
    monkeypatch.setenv("RECEIPTS_ARCHIVE_DIR", str(arch))
    monkeypatch.setattr(archive, "same_disk", lambda a, b: False)   # tmp_path is one disk
    with db.begin() as conn:
        conn.execute(text("TRUNCATE ledger.receipts RESTART IDENTITY CASCADE"))
    return db, full, arch


def add_receipt(db, rel, data, age_days, sha):
    storage._write(storage.root(), rel, data)
    with db.begin() as conn:
        return conn.execute(text(
            "INSERT INTO ledger.receipts (user_id, storage_uri, mime_type, sha256, uploaded_at) "
            "VALUES (1, :u, 'image/png', :h, :at) RETURNING id"),
            {"u": rel, "h": sha, "at": NOW - timedelta(days=age_days)}).scalar()


def row(db, table, rid):
    with db.connect() as conn:
        return conn.execute(text(f"SELECT storage_uri, mime_type, image_state FROM ledger.{table} WHERE id = :i"),
                            {"i": rid}).first()


def test_full_then_shrunk_on_the_archive_disk_then_removed(env):
    db, full, arch = env
    old = add_receipt(db, "u1/2026/10/aaa.png", png(), 61, "aaa")
    new = add_receipt(db, "u1/2026/12/bbb.png", png(), 10, "bbb")

    assert archive.run_once(db, NOW) == {"archived": 1, "removed": 0, "failed": 0}
    assert tuple(row(db, "receipts", old)) == ("u1/2026/10/aaa.jpg", "image/jpeg", "archived")
    assert row(db, "receipts", new).image_state == "full"
    assert not (full / "u1/2026/10/aaa.png").exists() and (full / "u1/2026/12/bbb.png").exists()
    with db.connect() as conn:
        data, mime = receipts.image(conn, 1, old)            # served from the archive disk
    small = Image.open(io.BytesIO(data))
    assert (mime, small.format, max(small.size)) == ("image/jpeg", "JPEG", 1600)
    assert (arch / "u1/2026/10/aaa.jpg").stat().st_size < len(png())

    assert archive.run_once(db, NOW + timedelta(days=179))["removed"] == 0
    assert archive.run_once(db, NOW + timedelta(days=181))["removed"] == 1
    assert row(db, "receipts", old).image_state == "removed"
    assert not (arch / "u1/2026/10/aaa.jpg").exists()
    with db.connect() as conn, pytest.raises(NotFound):
        receipts.image(conn, 1, old)


def test_a_file_another_row_still_uses_stays(env):
    db, full, _ = env
    rid = add_receipt(db, "u1/2026/10/ccc.png", png(400, 300), 61, "ccc")
    with db.begin() as conn:
        wallet = conn.execute(text("SELECT id FROM ledger.accounts WHERE user_id = 1 AND name = 'TrueMoney'")).scalar()
        sid = conn.execute(text(
            "INSERT INTO ledger.wallet_screenshots (user_id, account_id, storage_uri, mime_type, sha256, uploaded_at) "
            "VALUES (1, :a, 'u1/2026/10/ccc.png', 'image/png', 'ccc', :at) RETURNING id"),
            {"a": wallet, "at": NOW - timedelta(days=5)}).scalar()
    archive.run_once(db, NOW)
    assert row(db, "receipts", rid).image_state == "archived"
    assert (full / "u1/2026/10/ccc.png").exists()           # the recent screenshot still shows it in full
    with db.connect() as conn:
        assert wallets.image(conn, 1, sid)[1] == "image/png"


def test_nothing_moves_when_the_archive_disk_is_missing_or_off(env, monkeypatch):
    db, full, arch = env
    rid = add_receipt(db, "u1/2026/10/ddd.png", png(400, 300), 90, "ddd")
    monkeypatch.setattr(archive, "same_disk", lambda a, b: True)   # the HDD not mounted
    assert archive.run_once(db, NOW) is None
    monkeypatch.setattr(archive, "same_disk", lambda a, b: False)
    monkeypatch.setenv("RECEIPTS_ARCHIVE_DIR", "")                  # archive off
    assert archive.run_once(db, NOW) is None
    assert row(db, "receipts", rid).image_state == "full" and (full / "u1/2026/10/ddd.png").exists()


def test_an_unreadable_image_does_not_stop_the_others(env):
    db, _, _ = env
    bad = add_receipt(db, "u1/2026/10/eee.png", b"not an image", 70, "eee")
    good = add_receipt(db, "u1/2026/10/fff.png", png(400, 300), 70, "fff")
    assert archive.run_once(db, NOW) == {"archived": 1, "removed": 0, "failed": 1}
    assert (row(db, "receipts", bad).image_state, row(db, "receipts", good).image_state) == ("full", "archived")
