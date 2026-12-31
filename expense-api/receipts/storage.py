"""Receipt and wallet screenshot images on disk. The DB stores only the path, relative to RECEIPTS_DIR
while the image is in full (image_state 'full'), or to the archive folder once receipts/archive.py has
shrunk and moved it there ('archived').

Default RECEIPTS_DIR is <repo>/data/receipts, the same folder docker-compose mounts into the
expense-api container, so local runs and the container share the files.

RECEIPTS_ARCHIVE_DIR (optional) turns the archive on; it is the folder on the other disk. In docker the
container sees that folder at RECEIPTS_ARCHIVE_PATH (/data/receipts-archive), and RECEIPTS_ARCHIVE_DIR
keeps the host path only to say the archive is on.
"""
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic", "image/heif": "heif"}


def root() -> Path:
    default = Path(__file__).resolve().parents[2] / "data" / "receipts"
    return Path(os.environ.get("RECEIPTS_DIR") or default).resolve()


def archive_root() -> Optional[Path]:
    """The archive folder, or None when the archive is off."""
    if not os.environ.get("RECEIPTS_ARCHIVE_DIR", "").strip():
        return None
    return Path(os.environ.get("RECEIPTS_ARCHIVE_PATH") or os.environ["RECEIPTS_ARCHIVE_DIR"]).resolve()


def save(data: bytes, sha256: str, mime_type: str, when: datetime, user_id: int) -> str:
    """Write the image as u<user>/YYYY/MM/<sha256>.<ext> (atomic rename) and return that relative path.
    (Files saved before multi-user have no u<user>/ prefix; they belong to user 1.)"""
    rel = f"u{user_id}/{when:%Y}/{when:%m}/{sha256}.{EXT[mime_type]}"
    _write(root(), rel, data)
    return rel


def _write(base: Path, rel: str, data: bytes) -> None:
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)


def _path(base: Optional[Path], rel: str) -> Path:
    """The file for a stored path; refuses anything that resolves outside its folder."""
    if base is None:
        raise FileNotFoundError(rel)
    path = (base / rel).resolve()
    if base not in path.parents:
        raise FileNotFoundError(rel)
    return path


def location(rel: str, state: str = "full") -> Path:
    if state == "removed":
        raise FileNotFoundError(rel)
    return _path(archive_root() if state == "archived" else root(), rel)


def load(rel: str, state: str = "full") -> bytes:
    """Read an image by its stored path and image_state. FileNotFoundError when it is gone (removed, or
    the archive disk is not there)."""
    return location(rel, state).read_bytes()


def save_archived(rel: str, data: bytes) -> None:
    base = archive_root()
    if base is None:
        raise FileNotFoundError(rel)
    _write(base, rel, data)
