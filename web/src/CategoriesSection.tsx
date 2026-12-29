import { useState } from "react";
import { api } from "./api";
import type { Category } from "./types";

/** The shared category tree. Admins add top-level categories and subcategories, rename and delete them;
 * everyone else sees the list. Only leaves (categories without subcategories) take transactions. */
export function CategoriesSection({ categories, canEdit, onChanged }: {
  categories: Category[];
  canEdit: boolean;
  onChanged: () => Promise<void> | void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await onChanged();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const byOrder = (a: Category, b: Category) => a.sort_order - b.sort_order || a.id - b.id;
  const children = (id: number) => categories.filter((c) => c.parent_id === id).sort(byOrder);

  return (
    <section className="settings-section">
      <h2>หมวดหมู่</h2>
      <p className="muted small">
        ทุกคนในระบบใช้หมวดชุดเดียวกัน{canEdit ? "" : " (เฉพาะผู้ดูแลระบบแก้ได้)"} · เลือกให้รายการได้เฉพาะหมวดที่ไม่มีหมวดย่อย
        AI จะเริ่มใช้หมวดใหม่ตั้งแต่การจัดหมวดครั้งถัดไป · ลบได้เฉพาะหมวดที่ยังไม่มีรายการหรือกฎใช้อยู่
      </p>
      {error && <div className="message error">{error}</div>}
      {(["expense", "income"] as const).map((kind) => {
        const tops = categories.filter((c) => c.parent_id === null && c.kind === kind).sort(byOrder);
        return (
          <div key={kind} className="category-group">
            <h3>{kind === "expense" ? "รายจ่าย" : "รายรับ"}</h3>
            <ul className="category-tree">
              {tops.map((top) => (
                <li key={top.id}>
                  <CategoryRow c={top} canEdit={canEdit} busy={busy} run={run} />
                  <ul>
                    {children(top.id).map((c) => (
                      <li key={c.id}>
                        <CategoryRow c={c} canEdit={canEdit} busy={busy} run={run} />
                      </li>
                    ))}
                    {canEdit && (
                      <li>
                        <AddCategory placeholder={`หมวดย่อยใหม่ใน ${top.name_th}`} busy={busy}
                          onAdd={(name_th, name_en) => run(() => api.createCategory({ parent_id: top.id, name_th, name_en, kind }))} />
                      </li>
                    )}
                  </ul>
                </li>
              ))}
              {canEdit && (
                <li>
                  <AddCategory placeholder={`หมวด${kind === "expense" ? "รายจ่าย" : "รายรับ"}หลักใหม่`} busy={busy}
                    onAdd={(name_th, name_en) => run(() => api.createCategory({ parent_id: null, name_th, name_en, kind }))} />
                </li>
              )}
            </ul>
          </div>
        );
      })}
    </section>
  );
}

function CategoryRow({ c, canEdit, busy, run }: {
  c: Category;
  canEdit: boolean;
  busy: boolean;
  run: (fn: () => Promise<unknown>) => Promise<boolean>;
}) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(c.name_th);
  const label = (
    <>
      <span className={c.parent_id === null ? "category-top" : undefined}>{c.name_th}</span>
      {c.name_en !== c.name_th && <span className="muted small"> · {c.name_en}</span>}
    </>
  );
  if (!canEdit) return <div className="category-row">{label}</div>;
  if (editing)
    return (
      <form
        className="category-row"
        onSubmit={async (e) => {
          e.preventDefault();
          if (await run(() => api.updateCategory(c.id, { name_th: name.trim() }))) setEditing(false);
        }}
      >
        <input value={name} onChange={(e) => setName(e.target.value)} autoFocus required />
        <button type="submit" className="primary" disabled={busy || !name.trim()}>
          บันทึก
        </button>
        <button type="button" className="link" onClick={() => (setEditing(false), setName(c.name_th))}>
          ยกเลิก
        </button>
      </form>
    );
  return (
    <div className="category-row">
      {label}
      <button className="link small" onClick={() => setEditing(true)} disabled={busy}>
        เปลี่ยนชื่อ
      </button>
      <button
        className="link small"
        disabled={busy}
        onClick={() => window.confirm(`ลบหมวด "${c.name_th}" ใช่ไหม?`) && run(() => api.deleteCategory(c.id))}
      >
        ลบ
      </button>
    </div>
  );
}

function AddCategory({ placeholder, busy, onAdd }: {
  placeholder: string;
  busy: boolean;
  onAdd: (name_th: string, name_en: string | null) => Promise<boolean>;
}) {
  const [th, setTh] = useState("");
  const [en, setEn] = useState("");
  return (
    <form
      className="category-row category-add"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await onAdd(th.trim(), en.trim() || null)) {
          setTh("");
          setEn("");
        }
      }}
    >
      <input value={th} onChange={(e) => setTh(e.target.value)} placeholder={`+ ${placeholder}`} />
      {th.trim() && (
        <>
          <input value={en} onChange={(e) => setEn(e.target.value)} placeholder="ชื่ออังกฤษ (ไม่บังคับ)" />
          <button type="submit" className="primary" disabled={busy}>
            เพิ่ม
          </button>
        </>
      )}
    </form>
  );
}
