import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { CategorySelect, type Choice } from "./CategorySelect";
import { CHANNEL_LABEL, fmtMoney, fmtWhen } from "./format";
import { ReceiptPanel } from "./ReceiptPanel";
import { TxnDetailPanel } from "./TxnDetailPanel";
import { WalletImportPanel } from "./WalletImportPanel";
import type { Account, Category, Receipt, Status, Txn } from "./types";

const PAGE = 200;

function SourceBadge({ t, uncategorizedId }: { t: Txn; uncategorizedId?: number }) {
  if (t.kind === "transfer") {
    if (t.ref_transaction_id && t.category_source === "account") return <span className="badge badge-transfer">จ่ายบิลบัตร (จับคู่)</span>;
    const label = { account: "โอน (ตรงเลขบัญชี)", memory: "จำไว้ (โอน)" }[t.category_source as string] ?? "โอน";
    return <span className="badge badge-transfer">{label}</span>;
  }
  if (t.category_id === null) return <span className="badge badge-none">ยังไม่มีหมวด</span>;
  if (t.category_id === uncategorizedId) return <span className="badge badge-warn">ไม่แน่ใจ</span>;
  switch (t.category_source) {
    case "ai":
      return (
        <span className="badge badge-ai" title={t.ai_reason ?? ""}>
          AI {t.ai_confidence !== null ? `${Math.round(t.ai_confidence * 100)}%` : ""}
        </span>
      );
    case "memory":
      return <span className="badge badge-memory">จำไว้</span>;
    case "user":
      return <span className="badge badge-user">เลือกเอง</span>;
    case "manual":
      return <span className="badge badge-user">บันทึกเอง</span>;
    default:
      return null;
  }
}

export function ReviewPage({ categories, accounts }: { categories: Category[]; accounts: Account[] }) {
  const [status, setStatus] = useState<Status>("pending");
  const [month, setMonth] = useState("");
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<Txn[]>([]);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);
  const [receiptFor, setReceiptFor] = useState<{ txn: Txn; receipt: Receipt } | null>(null);
  const [uploading, setUploading] = useState<number | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  // the same upload, but phones open the camera straight away
  const cameraInput = useRef<HTMLInputElement>(null);
  const uploadTarget = useRef<Txn | null>(null);

  const [detailId, setDetailId] = useState<number | null>(null);
  const [walletImport, setWalletImport] = useState(false);
  const accountName = useMemo(() => new Map(accounts.map((a) => [a.id, a.name])), [accounts]);

  const uncategorizedId = useMemo(
    () => categories.find((c) => c.parent_id === null && c.name_en === "Uncategorized")?.id,
    [categories],
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await api.transactions({ status, month: month || undefined, limit: PAGE, offset });
      setItems(r.items);
      setTotal(r.total);
      setSelected(new Set());
    } catch (e) {
      setMessage({ kind: "error", text: `โหลดรายการไม่สำเร็จ: ${(e as Error).message}` });
    } finally {
      setLoading(false);
    }
  }, [status, month, offset]);

  useEffect(() => {
    load();
  }, [load]);

  const replace = (updated: Txn) => {
    const swap = (list: Txn[]): Txn[] =>
      list.map((t) => (t.id === updated.id ? { ...updated, children: t.children } : { ...t, children: swap(t.children) }));
    setItems((prev) => swap(prev));
  };

  const setCategory = async (t: Txn, choice: Choice) => {
    try {
      replace(await api.patch(t.id, choice));
    } catch (e) {
      setMessage({ kind: "error", text: `เปลี่ยนหมวดไม่สำเร็จ: ${(e as Error).message}` });
    }
  };

  // the rule is per payee, so reload: every row of that payee changes
  const setRemember = async (t: Txn, remember: boolean) => {
    try {
      await api.patch(t.id, { remember });
      await load();
    } catch (e) {
      setMessage({ kind: "error", text: `ตั้งค่าไม่สำเร็จ: ${(e as Error).message}` });
    }
  };

  const ignore = async (t: Txn) => {
    try {
      await api.patch(t.id, { status: t.status === "ignored" ? "pending" : "ignored" });
      await load();
    } catch (e) {
      setMessage({ kind: "error", text: `ทำรายการไม่สำเร็จ: ${(e as Error).message}` });
    }
  };

  const confirm = async (all: boolean) => {
    if (all && !window.confirm(`ยืนยันทุกรายการที่รอตรวจ (${total} รายการ) ใช่ไหม?`)) return;
    try {
      const r = await api.confirm(all ? { all: true } : { ids: [...selected] });
      setMessage({
        kind: "ok",
        text:
          `ยืนยันแล้ว ${r.confirmed} รายการ` +
          (r.remembered - r.remembered_transfers ? ` · จำหมวดของ ${r.remembered - r.remembered_transfers} ร้าน` : "") +
          (r.remembered_transfers ? ` · จำการโอน ${r.remembered_transfers} ปลายทาง` : "") +
          (r.applied_to_pending ? ` · อัปเดตรายการอื่นของผู้รับเดียวกัน ${r.applied_to_pending} รายการ` : ""),
      });
      await load();
    } catch (e) {
      setMessage({ kind: "error", text: `ยืนยันไม่สำเร็จ: ${(e as Error).message}` });
    }
  };

  const refresh = async () => {
    setSyncing(true);
    setMessage(null);
    try {
      const r = await api.sync();
      const added = Object.values(r.counts).reduce((s, c) => s + c.new, 0);
      const errors = Object.entries(r.counts).filter(([, c]) => c.error).map(([k, c]) => `${k}: ${c.error}`);
      setMessage({
        kind: errors.length ? "error" : "ok",
        text: `ดึงอีเมลแล้ว: รายการใหม่ ${added} รายการ` + (errors.length ? ` · มีปัญหา ${errors.join(", ")}` : ""),
      });
      await load();
    } catch (e) {
      const busy = e instanceof ApiError && e.status === 409;
      const text = busy && e.message.includes("Gmail")
        ? "ยังไม่ได้เชื่อม Gmail หรือสิทธิ์หมดอายุ เชื่อม Gmail ได้ที่ ตั้งค่า → Gmail ของฉัน"
        : busy ? "กำลังดึงอีเมลอยู่แล้ว รอสักครู่" : (e as Error).message;
      setMessage({ kind: "error", text });
    } finally {
      setSyncing(false);
    }
  };

  const pickReceipt = async (t: Txn, camera = false) => {
    // a receipt already read for this payment: open it instead of uploading again
    if (t.receipts > 0) {
      try {
        const list = await api.receipts(t.id);
        const last = list[list.length - 1];
        if (last) {
          setReceiptFor({ txn: t, receipt: last });
          return;
        }
      } catch {
        /* fall through to upload */
      }
    }
    uploadTarget.current = t;
    (camera ? cameraInput : fileInput).current?.click();
  };

  const onFile = async (file: File | undefined) => {
    const t = uploadTarget.current;
    if (!file || !t) return;
    setUploading(t.id);
    setMessage(null);
    try {
      const receipt = await api.uploadReceipt(t.id, file);
      setReceiptFor({ txn: t, receipt });
    } catch (e) {
      setMessage({ kind: "error", text: `อัปโหลดใบเสร็จไม่สำเร็จ: ${(e as Error).message}` });
    } finally {
      setUploading(null);
      if (fileInput.current) fileInput.current.value = "";
      if (cameraInput.current) cameraInput.current.value = "";
    }
  };

  const undoSplit = async (t: Txn) => {
    if (!window.confirm("ยกเลิกการแยกรายการจากใบเสร็จ? (รูปใบเสร็จยังเก็บไว้)")) return;
    try {
      await api.undoReceipt(t.id);
      await load();
    } catch (e) {
      setMessage({ kind: "error", text: (e as Error).message });
    }
  };

  const unlinkOrders = async (t: Txn) => {
    if (!window.confirm("รายการนี้ไม่ใช่การจ่ายคำสั่งซื้อเหล่านี้? ระบบจะเอาคำสั่งซื้อออกและไม่จับคู่กับรายการนี้อีก")) return;
    try {
      await api.unlinkOrders(t.id);
      await load();
    } catch (e) {
      setMessage({ kind: "error", text: (e as Error).message });
    }
  };

  const toggle = (set: Set<number>, id: number) => {
    const next = new Set(set);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  };
  const allChecked = items.length > 0 && items.every((t) => selected.has(t.id));
  const selectedTotal = items.filter((t) => selected.has(t.id)).reduce((s, t) => s + t.amount, 0);

  const renderRow = (t: Txn, depth: number) => {
    const isLeaf = t.children.length === 0;
    // an order's items are what get categories: always show them under the order
    const open = expanded.has(t.id) || t.node_type === "order";
    const editable = t.status !== "confirmed" || isLeaf; // confirmed leaves can still be re-categorized
    return (
      <Fragment key={t.id}>
        <tr className={depth ? "child-row" : selected.has(t.id) ? "selected" : undefined}>
          <td className="c-check">
            {depth === 0 && status === "pending" && (
              <input
                type="checkbox"
                aria-label="เลือก"
                checked={selected.has(t.id)}
                onChange={() => setSelected((s) => toggle(s, t.id))}
              />
            )}
          </td>
          <td className="c-date nowrap muted">{fmtWhen(t.occurred_at, t.has_time)}</td>
          <td className="c-merchant" style={{ paddingLeft: 8 + depth * 20 }}>
            {!isLeaf && t.node_type !== "order" && (
              <button className="link" onClick={() => setExpanded((s) => toggle(s, t.id))}>
                {expanded.has(t.id) ? "▾" : "▸"}
              </button>
            )}{" "}
            <button className="merchant merchant-link" onClick={() => setDetailId(t.id)} title="ดูรายละเอียด">
              {t.merchant_raw ?? "—"}
            </button>
            {t.needs_review && <span className="badge badge-warn">ยอดลูกไม่ตรง</span>}
            {depth === 0 && t.children.some((c) => c.node_type === "order") && (
              <span className="badge">คำสั่งซื้อ {t.children.filter((c) => c.node_type === "order").length} รายการ</span>
            )}
            <div className="muted small">
              {depth === 0 && <span className="account">{accountName.get(t.account_id) ?? `บัญชี #${t.account_id}`} · </span>}
              {depth > 0 && t.description ? t.description : CHANNEL_LABEL[t.channel ?? ""] ?? t.channel ?? CHANNEL_LABEL[t.node_type] ?? t.node_type}
            </div>
            {t.note && <div className="small note">📝 {t.note}</div>}
          </td>
          <td className="c-amount num">{fmtMoney(t.amount)}</td>
          <td className="c-cat">
            {isLeaf && (t.kind === "expense" || t.kind === "transfer") ? (
              <CategorySelect
                categories={categories}
                accounts={accounts}
                fromAccountId={t.account_id}
                categoryId={t.category_id}
                transferAccountId={t.kind === "transfer" ? t.counter_account_id : null}
                disabled={!editable}
                onChange={(choice) => setCategory(t, choice)}
              />
            ) : (
              <span className="muted small">{t.kind === "opening" ? "ยอดยกมา" : t.kind === "income" ? "รายรับ" : t.node_type === "order" ? "เลือกหมวดที่สินค้าข้างล่าง" : "ดูรายการย่อย"}</span>
            )}
            {isLeaf && t.merchant_key && (
              <label className="remember small muted" title="ผู้รับที่แต่ละครั้งเป็นคนละเรื่อง เช่น โอนให้เพื่อน">
                <input
                  type="checkbox"
                  checked={t.memory_action === "ask"}
                  onChange={(e) => setRemember(t, !e.target.checked)}
                />{" "}
                ไม่ต้องจำผู้รับนี้
              </label>
            )}
          </td>
          <td className="c-src">
            {isLeaf && (t.kind === "expense" || t.kind === "transfer") && (
              <SourceBadge t={t} uncategorizedId={uncategorizedId} />
            )}
            {t.memory_action === "ask" && <span className="badge badge-none">ไม่จำ</span>}
          </td>
          <td className="c-act nowrap">
            {depth === 0 && t.status !== "confirmed" && (
              <button className="link" onClick={() => ignore(t)}>
                {t.status === "ignored" ? "กู้คืน" : "ไม่นับ"}
              </button>
            )}
            {depth === 0 && t.status === "pending" && t.kind === "expense" && isLeaf && (
              uploading === t.id ? (
                <span className="muted small">กำลังอ่าน…</span>
              ) : t.receipts > 0 ? (
                <button className="link" onClick={() => pickReceipt(t)}>
                  ใบเสร็จ
                </button>
              ) : (
                <>
                  <button className="link" onClick={() => pickReceipt(t)} title="เลือกรูปใบเสร็จที่มีอยู่">
                    อัปโหลดใบเสร็จ
                  </button>
                  <button className="link" onClick={() => pickReceipt(t, true)} title="เปิดกล้องถ่ายใบเสร็จ">
                    ถ่ายรูปใบเสร็จ
                  </button>
                </>
              )
            )}
            {depth === 0 && t.status === "pending" && t.children.some((c) => c.node_type === "order") && (
              <button className="link" onClick={() => unlinkOrders(t)}>
                ไม่ใช่คำสั่งซื้อนี้
              </button>
            )}
            {depth === 0 && t.status === "pending" && !isLeaf && t.children.some((c) => c.receipt_id) && (
              <button className="link" onClick={() => undoSplit(t)}>
                ยกเลิกการแยก
              </button>
            )}
          </td>
        </tr>
        {receiptFor?.txn.id === t.id && (
          <tr className="receipt-row">
            <td colSpan={7}>
              <ReceiptPanel
                txn={t}
                receipt={receiptFor.receipt}
                categories={categories}
                onReread={(r) => setReceiptFor({ txn: t, receipt: r })}
                onCancel={() => setReceiptFor(null)}
                onDone={async (text) => {
                  setReceiptFor(null);
                  setMessage({ kind: "ok", text });
                  setExpanded((s) => new Set(s).add(t.id));
                  await load();
                }}
              />
            </td>
          </tr>
        )}
        {open && t.children.map((c) => renderRow(c, depth + 1))}
      </Fragment>
    );
  };

  return (
    <section>
      <input
        ref={fileInput}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
        hidden
        onChange={(e) => onFile(e.target.files?.[0])}
      />
      <input
        ref={cameraInput}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
        capture="environment"
        hidden
        onChange={(e) => onFile(e.target.files?.[0])}
      />
      <div className="toolbar">
        <div className="tabs" role="tablist">
          {(["pending", "confirmed", "ignored"] as Status[]).map((s) => (
            <button
              key={s}
              role="tab"
              aria-selected={status === s}
              className={status === s ? "tab active" : "tab"}
              onClick={() => {
                setStatus(s);
                setOffset(0);
              }}
            >
              {{ pending: "รอตรวจ", confirmed: "ยืนยันแล้ว", ignored: "ไม่นับ" }[s]}
            </button>
          ))}
        </div>
        <label className="muted small">
          เดือน{" "}
          <input
            type="month"
            value={month}
            onChange={(e) => {
              setMonth(e.target.value);
              setOffset(0);
            }}
          />
        </label>
        <div className="spacer" />
        <button onClick={refresh} disabled={syncing} title="ดึงอีเมลธนาคาร/บัตรใหม่จาก Gmail แล้วจัดหมวด">
          {syncing ? "กำลังดึงอีเมล…" : "⟳ ดึงอีเมลใหม่"}
        </button>
        <button onClick={() => setWalletImport(true)} title="ถ่ายรูปหน้าประวัติรายการในแอป TrueMoney, wallet อื่น หรือแอปบัตรเครดิต">
          นำเข้ารูปจากแอป
        </button>
        {status === "pending" && (
          <>
            <button className="primary" disabled={selected.size === 0} onClick={() => confirm(false)}>
              ยืนยันที่เลือก ({selected.size})
            </button>
            <button disabled={total === 0} onClick={() => confirm(true)}>
              ยืนยันทั้งหมด
            </button>
          </>
        )}
      </div>

      {syncing && <p className="muted small">ครั้งแรกอาจใช้หลายนาที เพราะต้องดึงอีเมลย้อนหลัง 3 เดือน</p>}
      {message && (
        <div className={`message ${message.kind}`} role="status">
          {message.text}
          <button className="link" onClick={() => setMessage(null)} aria-label="ปิด">
            ✕
          </button>
        </div>
      )}

      <div className="muted small summary-line">
        {loading ? "กำลังโหลด…" : `${total} รายการ`}
        {selected.size > 0 && ` · เลือก ${selected.size} รายการ รวม ${fmtMoney(selectedTotal)}`}
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>
                {status === "pending" && (
                  <input
                    type="checkbox"
                    aria-label="เลือกทั้งหน้า"
                    checked={allChecked}
                    onChange={() => setSelected(allChecked ? new Set() : new Set(items.map((t) => t.id)))}
                  />
                )}
              </th>
              <th>วันที่</th>
              <th>ร้าน / ผู้รับ</th>
              <th className="num">จำนวนเงิน</th>
              <th>หมวด</th>
              <th>ที่มา</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {items.map((t) => renderRow(t, 0))}
            {!loading && items.length === 0 && (
              <tr>
                <td colSpan={7} className="empty">
                  {status === "pending" ? "ไม่มีรายการรอตรวจ กดปุ่ม ดึงอีเมลใหม่ เพื่อดึงรายการจาก Gmail" : "ไม่มีรายการ"}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {total > PAGE && (
        <div className="pager">
          <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            ก่อนหน้า
          </button>
          <span className="muted small">
            {offset + 1}–{Math.min(offset + PAGE, total)} จาก {total}
          </span>
          <button disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
            ถัดไป
          </button>
        </div>
      )}
      {detailId !== null && <TxnDetailPanel id={detailId} onClose={() => setDetailId(null)} onChanged={load} />}
      {walletImport && <WalletImportPanel accounts={accounts} onClose={() => setWalletImport(false)} onSaved={load} />}
    </section>
  );
}
