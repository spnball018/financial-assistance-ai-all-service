"""When the database was last backed up, for the settings page (admins only).

db-backup (docker-compose.yml) writes /backups/status/<target>.ok and .error, each "<UTC time> <detail>",
after every run: target "local" for the dump in ./data/backups, "ftp1" for the FTP upload (ftp1.target
holds the URL without a password) and "copy" for the copy to another disk (copy.target holds the folder). scripts/backup.sh writes manual-<time>/ folders.
expense-api mounts the folder read-only (BACKUPS_DIR)."""
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends

from app.auth import Principal, require_admin

router = APIRouter(tags=["backup"])


def _dir() -> Path:
    return Path(os.environ.get("BACKUPS_DIR", "data/backups"))


def _mark(path: Path) -> Optional[dict]:
    """{"at", "detail"} from a status file, or None."""
    try:
        line = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    when, _, detail = line.partition(" ")
    try:
        at = datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return {"at": at, "detail": detail[:500]}


def _target(status: Path, name: str, where: Optional[str]) -> dict:
    ok, err = _mark(status / f"{name}.ok"), _mark(status / f"{name}.error")
    # an error older than the last success is history: the latest run worked
    if err and ok and err["at"] < ok["at"]:
        err = None
    return {"name": name, "where": where, "last_ok": ok, "last_error": err}


@router.get("/backup-status")
def backup_status(admin: Principal = Depends(require_admin)):
    """The nightly backup and its FTP uploads (each: last success and, if newer, last error), the dumps in
    the folder, and the latest manual backup. `available` false: the folder is not mounted here."""
    root = _dir()
    if not root.is_dir():
        return {"available": False, "targets": [], "dumps": 0, "latest_dump": None, "latest_manual": None}
    status = root / "status"
    targets = [_target(status, "local", "data/backups")]
    for name in ("ftp1", "copy"):
        where = status / f"{name}.target"
        if where.is_file():
            targets.append(_target(status, name, where.read_text(encoding="utf-8", errors="replace").strip()[:300]))
    dumps = sorted(root.glob("financial-*.dump"), key=lambda p: p.stat().st_mtime)
    manual = sorted((p for p in root.glob("manual-*") if p.is_dir()), key=lambda p: p.stat().st_mtime)

    def info(p: Path) -> dict:
        st = p.stat()
        return {"name": p.name, "at": datetime.fromtimestamp(st.st_mtime, timezone.utc), "size": st.st_size}

    return {"available": True, "targets": targets, "dumps": len(dumps),
            "latest_dump": info(dumps[-1]) if dumps else None, "latest_manual": info(manual[-1]) if manual else None}
