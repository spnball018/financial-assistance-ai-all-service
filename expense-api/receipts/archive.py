"""Images age out, once a day (run(), started by app/main.py's lifespan), only when RECEIPTS_ARCHIVE_DIR
is set:

1. full for RECEIPTS_FULL_DAYS (60) after upload, in RECEIPTS_DIR
2. then shrunk to a readable JPEG (long edge RECEIPTS_ARCHIVE_EDGE, 1600 px, quality 70) and moved to the
   archive folder, a power-saving disk that is slow to spin up: only old images are read from it
3. deleted RECEIPTS_ARCHIVE_DAYS (180) after that; the receipt or screenshot row and what was read from
   it stay, with image_state 'removed'

Both receipts and wallet screenshots. A file is deleted only when no other row still points at it. The
archive folder must be on another disk than RECEIPTS_DIR: on the same disk it is taken as the archive
disk not being mounted, and nothing is moved. RECEIPTS_ARCHIVE_TIME: Bangkok time of day, 03:30."""
import asyncio
import io
import logging
import os
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Optional

import anyio
from sqlalchemy import text

from app.db import get_engine
from funds.scheduler import BANGKOK, seconds_until_next
from receipts import storage

log = logging.getLogger(__name__)
TABLES = ("receipts", "wallet_screenshots")
_LOCK = 734_210_026      # pg advisory lock key for the archive run
QUALITY = 70


def _days(name: str, default: int) -> timedelta:
    return timedelta(days=int(os.environ.get(name) or default))


def shrink(data: bytes, edge: int) -> bytes:
    """A smaller JPEG that is still readable: long edge at most `edge` px, turned upright by its EXIF."""
    from PIL import Image, ImageOps
    from pillow_heif import register_heif_opener

    register_heif_opener()
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if img.mode != "RGB":
        img = img.convert("RGB")
    img.thumbnail((edge, edge))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=QUALITY, optimize=True)
    return out.getvalue()


def same_disk(a: Path, b: Path) -> bool:
    return a.stat().st_dev == b.stat().st_dev


def _shared(conn, rel: str, state: str) -> int:
    """How many rows (of both tables) point at this file."""
    return sum(conn.execute(text(f"SELECT count(*) FROM ledger.{t} WHERE storage_uri = :u AND image_state = :s"),
                            {"u": rel, "s": state}).scalar() for t in TABLES)


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def run_once(engine, now: Optional[datetime] = None) -> Optional[dict]:
    """Move images past the full period, delete those past the archive period. None when the archive is
    off, its disk is missing, or another process is running it."""
    archive = storage.archive_root()
    if archive is None:
        return None
    full = storage.root()
    if not archive.is_dir() or same_disk(archive, full):
        log.warning("image archive: %s is not on its own disk (not mounted?); nothing moved", archive)
        return None
    now = now or datetime.now(timezone.utc)
    edge = int(os.environ.get("RECEIPTS_ARCHIVE_EDGE") or 1600)
    out = {"archived": 0, "removed": 0, "failed": 0}
    with engine.connect() as lock:
        if not lock.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _LOCK}).scalar():
            return None
        try:
            for t in TABLES:
                _archive(engine, t, now - _days("RECEIPTS_FULL_DAYS", 60), edge, now, out)
                _remove(engine, t, now - _days("RECEIPTS_ARCHIVE_DAYS", 180), out)
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _LOCK})
            lock.commit()
    log.info("image archive: %s", out)
    return out


def _archive(engine, table: str, before: datetime, edge: int, now: datetime, out: dict) -> None:
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT id, storage_uri FROM ledger.{table} "
                                 "WHERE image_state = 'full' AND uploaded_at < :b ORDER BY id"), {"b": before}).all()
    for r in rows:
        try:
            src = storage.location(r.storage_uri)
            small = shrink(src.read_bytes(), edge)
            rel = str(Path(r.storage_uri).with_suffix(".jpg"))
            storage.save_archived(rel, small)
            with engine.begin() as conn:
                conn.execute(text(f"UPDATE ledger.{table} SET storage_uri = :u, mime_type = 'image/jpeg', "
                                  "image_state = 'archived', image_state_at = :now WHERE id = :id"),
                             {"u": rel, "now": now, "id": r.id})
                left = _shared(conn, r.storage_uri, "full")
            if not left:
                _unlink(src)
            out["archived"] += 1
        except Exception:   # one unreadable image must not stop the others
            log.exception("image archive: %s %s", table, r.id)
            out["failed"] += 1


def _remove(engine, table: str, before: datetime, out: dict) -> None:
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT id, storage_uri FROM ledger.{table} "
                                 "WHERE image_state = 'archived' AND image_state_at < :b ORDER BY id"),
                            {"b": before}).all()
    for r in rows:
        with engine.begin() as conn:
            conn.execute(text(f"UPDATE ledger.{table} SET image_state = 'removed', image_state_at = now() "
                              "WHERE id = :id"), {"id": r.id})
            left = _shared(conn, r.storage_uri, "archived")
        if not left:
            try:
                _unlink(storage.location(r.storage_uri, "archived"))
            except FileNotFoundError:
                pass
        out["removed"] += 1


async def run() -> None:
    if storage.archive_root() is None:
        return
    at = time.fromisoformat(os.environ.get("RECEIPTS_ARCHIVE_TIME") or "03:30")
    while True:
        await asyncio.sleep(seconds_until_next([at], datetime.now(BANGKOK)))
        try:
            await anyio.to_thread.run_sync(lambda: run_once(get_engine()))
        except Exception:   # a bad night must not stop the next one
            log.exception("image archive failed")
