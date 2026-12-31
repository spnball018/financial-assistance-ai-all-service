"""Settings > Backup reads the status files db-backup writes."""
import os
import time

from fastapi.testclient import TestClient

from app.auth import Principal, require_user
from app.main import app


def write(path, text, mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if mtime:
        os.utime(path, (mtime, mtime))


def test_status_of_each_target(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUPS_DIR", str(tmp_path))
    s = tmp_path / "status"
    write(s / "local.ok", "2026-12-28T17:00:00Z financial-20261229-0000.dump\n")
    write(s / "local.error", "2026-12-27T17:00:00Z pg_dump: connection refused\n")   # older: history
    write(s / "ftp1.target", "ftp://nas/pfa/\n")
    write(s / "ftp1.ok", "2026-12-27T17:00:05Z financial-20261228-0000.dump\n")
    write(s / "ftp1.error", "2026-12-28T17:00:05Z curl: (67) Access denied\n")
    write(s / "copy.ok", "2026-12-28T17:00:05Z x.dump\n")   # no copy.target: not configured any more
    now = time.time()
    write(tmp_path / "financial-20261228-0000.dump", "a", now - 86400)
    write(tmp_path / "financial-20261229-0000.dump", "bb", now)
    write(tmp_path / "manual-20261201-1000" / "financial.dump", "c")

    r = TestClient(app).get("/backup-status").json()
    assert r["available"] is True
    assert [(t["name"], t["where"], t["last_ok"]["at"], t["last_error"] and t["last_error"]["detail"])
            for t in r["targets"]] == [
        ("local", "data/backups", "2026-12-28T17:00:00+00:00", None),
        ("ftp1", "ftp://nas/pfa/", "2026-12-27T17:00:05+00:00", "curl: (67) Access denied")]
    assert (r["dumps"], r["latest_dump"]["name"], r["latest_dump"]["size"]) == (2, "financial-20261229-0000.dump", 2)
    assert r["latest_manual"]["name"] == "manual-20261201-1000"


def test_not_mounted_and_admins_only(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUPS_DIR", str(tmp_path / "missing"))
    assert TestClient(app).get("/backup-status").json()["available"] is False
    app.dependency_overrides[require_user] = lambda: Principal(user_id=1, email="m@example.com", role="member",
                                                               via="session")
    assert TestClient(app).get("/backup-status").status_code == 403


def test_copy_to_another_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("BACKUPS_DIR", str(tmp_path))
    write(tmp_path / "status" / "copy.target", "/mnt/backup-hdd/pfa\n")
    write(tmp_path / "status" / "copy.error", "2026-12-30T17:00:00Z /mnt/backup-hdd/pfa อยู่บนดิสก์เดียวกับ data/backups\n")
    r = TestClient(app).get("/backup-status").json()
    assert [(t["name"], t["where"], t["last_ok"], t["last_error"]["at"]) for t in r["targets"][1:]] == [
        ("copy", "/mnt/backup-hdd/pfa", None, "2026-12-30T17:00:00+00:00")]
