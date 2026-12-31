import { useEffect, useState } from "react";
import { api } from "./api";
import { fmtWhen } from "./format";
import type { BackupStatus, BackupTarget } from "./types";

/** A backup older than this is shown as a warning (it runs every 24 hours). */
const STALE_HOURS = 36;

const ago = (iso: string) => {
  const h = (Date.now() - new Date(iso).getTime()) / 3_600_000;
  if (h < 1) return "ไม่ถึงชั่วโมงที่แล้ว";
  if (h < 48) return `${Math.floor(h)} ชั่วโมงที่แล้ว`;
  return `${Math.floor(h / 24)} วันที่แล้ว`;
};
const fmtSize = (b: number) => (b >= 1 << 20 ? `${(b / (1 << 20)).toFixed(1)} MB` : `${Math.ceil(b / 1024)} KB`);

function label(t: BackupTarget) {
  return { local: "ในเครื่อง (data/backups)", ftp1: "FTP", copy: "HDD backup" }[t.name] ?? t.name;
}

/** Settings > Backup (admins): when the nightly backup and each FTP upload last succeeded. */
export function BackupSection() {
  const [status, setStatus] = useState<BackupStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.backupStatus().then(setStatus, (e: Error) => setError(e.message));
  }, []);

  return (
    <section className="settings-section">
      <h2>Backup</h2>
      <p className="muted small">
        ระบบ backup ฐานข้อมูลทุก 24 ชั่วโมง (เฉพาะ server ที่รันด้วย profile tunnel หรือ public) ส่งขึ้น FTP และคัดลอกไป HDD อีกลูกได้
        ตั้งค่าใน <code>./.env</code>: <code>BACKUP_FTP_URL</code>, <code>BACKUP_FTP_USER</code>, <code>BACKUP_FTP_PASSWORD</code>,{" "}
        <code>BACKUP_COPY_DIR</code> แล้วรัน <code>deploy/deploy.sh</code> · รูปใบเสร็จไม่รวมใน backup อัตโนมัติ ใช้{" "}
        <code>scripts/backup.sh</code>
      </p>
      {error && <div className="message error">{error}</div>}
      {status && !status.available && (
        <p className="warn-text">ไม่เห็นโฟลเดอร์ backup จากเซิร์ฟเวอร์นี้ (ยังไม่ได้ mount <code>./data/backups</code> ให้ expense-api)</p>
      )}
      {status?.available && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ปลายทาง</th>
                <th>สำเร็จล่าสุด</th>
                <th>สถานะ</th>
              </tr>
            </thead>
            <tbody>
              {status.targets.map((t) => {
                const stale = !t.last_ok || Date.now() - new Date(t.last_ok.at).getTime() > STALE_HOURS * 3_600_000;
                return (
                  <tr key={t.name}>
                    <td>
                      {label(t)}
                      {t.name !== "local" && t.where && <div className="muted small">{t.where}</div>}
                    </td>
                    <td className="nowrap">
                      {t.last_ok ? (
                        <>
                          {fmtWhen(t.last_ok.at, true)}
                          <div className="muted small">{ago(t.last_ok.at)}</div>
                        </>
                      ) : (
                        <span className="muted">ยังไม่เคย</span>
                      )}
                    </td>
                    <td>
                      {t.last_error ? (
                        <span className="error-text small">
                          ล้มเหลว {fmtWhen(t.last_error.at, true)}: {t.last_error.detail}
                        </span>
                      ) : stale ? (
                        <span className="warn-text small">ไม่ได้ backup นานเกิน {STALE_HOURS} ชั่วโมง</span>
                      ) : (
                        <span className="ok-text small">ปกติ</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {status?.available && (
        <p className="muted small">
          ไฟล์ในเครื่อง {status.dumps} ไฟล์
          {status.latest_dump && ` · ล่าสุด ${status.latest_dump.name} (${fmtSize(status.latest_dump.size)})`}
          {status.latest_manual && ` · backup เองครั้งล่าสุด ${fmtWhen(status.latest_manual.at, true)}`}
        </p>
      )}
    </section>
  );
}
