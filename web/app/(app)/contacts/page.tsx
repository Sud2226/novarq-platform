"use client";
import { useEffect, useState } from "react";
import { Empty, ErrorBox, Modal, PageHeader } from "@/components/ui";
import { api, qs } from "@/lib/api";
import { date } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Contact } from "@/lib/types";

export default function Contacts() {
  const [q, setQ] = useState("");
  const [d, setD] = useState("");
  useEffect(() => { const t = setTimeout(() => setD(q), 250); return () => clearTimeout(t); }, [q]);
  const { data, error, reload } = useApi<Contact[]>("/contacts" + qs({ q: d }));
  const [edit, setEdit] = useState<Partial<Contact> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!edit) return;
    const body = { name: edit.name, email: edit.email || null, phone: edit.phone || null, company: edit.company || null };
    try { edit.id ? await api(`/contacts/${edit.id}`, { method: "PATCH", body }) : await api("/contacts", { body }); setEdit(null); reload(); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <>
      <PageHeader title="Contacts" actions={<button className="btn-primary" onClick={() => { setErr(null); setEdit({}); }}>+ New contact</button>} />
      <input className="input mb-4 max-w-sm" placeholder="Search contacts…" value={q} onChange={(e) => setQ(e.target.value)} />
      <ErrorBox error={error} />
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[640px]">
          <thead className="border-b border-slate-200 bg-slate-50"><tr><th className="th">Name</th><th className="th">Company</th><th className="th">Email</th><th className="th">Phone</th><th className="th">Added</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data?.map((c) => (
              <tr key={c.id} className="cursor-pointer hover:bg-slate-50" onClick={() => { setErr(null); setEdit(c); }}>
                <td className="td font-medium">{c.name}</td><td className="td">{c.company || "—"}</td>
                <td className="td">{c.email ? <a className="text-brand-600" href={`mailto:${c.email}`} onClick={(e) => e.stopPropagation()}>{c.email}</a> : "—"}</td>
                <td className="td">{c.phone ? <a className="text-brand-600" href={`tel:${c.phone}`} onClick={(e) => e.stopPropagation()}>{c.phone}</a> : "—"}</td>
                <td className="td text-slate-500">{date(c.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {data?.length === 0 && <Empty>No contacts. Contacts are also created automatically with leads.</Empty>}
      </div>
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? "Edit contact" : "New contact"}>
        {edit && (
          <form onSubmit={save} className="space-y-3">
            <ErrorBox error={err} />
            {(["name", "company", "email", "phone"] as const).map((k) => (
              <div key={k}><label className="label">{k[0].toUpperCase() + k.slice(1)}</label><input className="input" required={k === "name"} type={k === "email" ? "email" : "text"} value={edit[k] ?? ""} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} /></div>
            ))}
            <div className="flex justify-end"><button className="btn-primary">Save</button></div>
          </form>
        )}
      </Modal>
    </>
  );
}
