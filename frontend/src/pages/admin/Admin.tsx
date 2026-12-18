import { useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { AdminSummary, AdminUser, Page, Stats } from "@/api/types";
import { useToast } from "@/components/Toast";
import { ErrorAlert, Loading, Modal, PageHeader, Spin } from "@/components/ui";
import { cap, date } from "@/lib/format";

export default function Admin() {
  const [tab, setTab] = useState<"users" | "summaries">("users");
  const stats = useQuery({ queryKey: ["admin", "stats"], queryFn: async () => (await api.get<Stats>("/admin/stats")).data });
  return (
    <div className="container-xl">
      <PageHeader title="Admin" subtitle="Manage users and public summaries. Admins cannot open anyone's data." />
      <div className="row g-3 mb-4">
        {stats.data && ([
          ["Users", stats.data.users], ["Owners", stats.data.owners], ["Requesters", stats.data.requesters],
          ["Records", stats.data.records], ["Published", stats.data.published_summaries],
          ["Open requests", stats.data.open_requests], ["Active access", stats.data.active_grants],
        ] as [string, number][]).map(([l, v]) => (
          <div key={l} className="col-6 col-md-3 col-xl">
            <div className="card stat"><div className="card-body py-3"><div className="value">{v}</div><div className="label">{l}</div></div></div>
          </div>
        ))}
      </div>
      <ul className="nav nav-pills mb-3 gap-1">
        <li className="nav-item"><button className={`nav-link ${tab === "users" ? "active" : ""}`} onClick={() => setTab("users")}>Users</button></li>
        <li className="nav-item"><button className={`nav-link ${tab === "summaries" ? "active" : ""}`} onClick={() => setTab("summaries")}>Summaries</button></li>
      </ul>
      {tab === "users" ? <Users /> : <Summaries />}
    </div>
  );
}

function Users() {
  const [q, setQ] = useState("");
  const [target, setTarget] = useState<AdminUser | null>(null);
  const [page, setPage] = useState(1);
  const qc = useQueryClient();
  const toast = useToast();
  const users = useQuery({
    queryKey: ["admin", "users", q, page],
    queryFn: async () => (await api.get<Page<AdminUser>>("/admin/users", { params: { q: q || undefined, page } })).data,
    placeholderData: keepPreviousData,
  });
  const block = useMutation({
    mutationFn: async ({ id, blocked }: { id: string; blocked: boolean }) => (await api.post<AdminUser>(`/admin/users/${id}/block`, { blocked })).data,
    onSuccess: (u) => { setTarget(null); qc.invalidateQueries({ queryKey: ["admin"] }); toast(u.is_active ? `${u.email} unblocked` : `${u.email} blocked and signed out`, u.is_active ? "success" : "info"); },
  });
  const pages = users.data ? Math.max(1, Math.ceil(users.data.total / users.data.page_size)) : 1;
  return (
    <div className="card">
      <div className="card-body">
        <input className="form-control mb-3" placeholder="Search email, name or code" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <ErrorAlert error={users.error ?? block.error} />
        {users.isLoading ? <Loading /> : (
          <div className="table-responsive">
            <table className="table align-middle mb-0">
              <thead><tr className="small text-secondary"><th>User</th><th>Roles</th><th className="d-none d-md-table-cell">Codes</th><th className="d-none d-md-table-cell">Joined</th><th>Status</th><th /></tr></thead>
              <tbody>
                {users.data?.items.map((u) => (
                  <tr key={u.id}>
                    <td><div className="fw-semibold">{u.display_name}</div><div className="small text-muted-2">{u.email}</div></td>
                    <td className="small">{[u.is_owner && "Owner", u.is_requester && "Requester", u.is_admin && "Admin"].filter(Boolean).join(", ")}</td>
                    <td className="small d-none d-md-table-cell">{[u.is_owner && u.owner_code, u.is_requester && u.requester_code].filter(Boolean).join(" · ") || "—"}</td>
                    <td className="small d-none d-md-table-cell">{date(u.created_at)}</td>
                    <td>{u.is_active ? <span className="pill pill-success">Active</span> : <span className="pill pill-danger">Blocked</span>}</td>
                    <td className="text-end">
                      {!u.is_admin && (
                        <button className={`btn btn-sm ${u.is_active ? "btn-outline-danger" : "btn-outline-success"}`} disabled={block.isPending}
                          onClick={() => (u.is_active ? setTarget(u) : block.mutate({ id: u.id, blocked: false }))}>{u.is_active ? "Block" : "Unblock"}</button>
                      )}
                    </td>
                  </tr>
                ))}
                {users.data?.items.length === 0 && (
                  <tr><td colSpan={6} className="text-center text-secondary py-4">No users match “{q}”.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}
        {pages > 1 && (
          <div className="d-flex justify-content-end gap-2 mt-3">
            <button className="btn btn-sm btn-light border" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
            <button className="btn btn-sm btn-light border" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        )}
      </div>
      <Modal show={!!target} title="Block this user?" onClose={() => setTarget(null)}
        footer={<>
          <button className="btn btn-light" onClick={() => setTarget(null)}>Cancel</button>
          <button className="btn btn-danger" disabled={block.isPending} onClick={() => target && !block.isPending && block.mutate({ id: target.id, blocked: true })}>
            {block.isPending && <Spin />}Block and sign out
          </button>
        </>}>
        <p className="mb-2"><strong>{target?.display_name}</strong> ({target?.email}) won't be able to sign in, and every open session ends now.</p>
        <p className="small text-secondary mb-0">Their published summaries leave search while blocked. You can unblock them later.</p>
      </Modal>
    </div>
  );
}

function Summaries() {
  const [status, setStatus] = useState("published");
  const [target, setTarget] = useState<AdminSummary | null>(null);
  const [reason, setReason] = useState("");
  const qc = useQueryClient();
  const toast = useToast();
  const list = useQuery({
    queryKey: ["admin", "summaries", status],
    queryFn: async () => (await api.get<Page<AdminSummary>>("/admin/summaries", { params: { status, page_size: 100 } })).data,
  });
  const remove = useMutation({
    mutationFn: async () => (await api.post(`/admin/summaries/${target!.id}/remove`, { reason })).data,
    onSuccess: () => { setTarget(null); setReason(""); qc.invalidateQueries({ queryKey: ["admin"] }); toast("Summary removed from search", "info"); },
  });
  const restore = useMutation({
    mutationFn: async (id: string) => (await api.post(`/admin/summaries/${id}/restore`)).data,
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin"] }); toast("Restored as draft. The owner must publish again."); },
  });
  return (
    <div className="card">
      <div className="card-body">
        <div className="btn-group mb-3">
          {["published", "removed"].map((s) => (
            <button key={s} className={`btn btn-sm ${status === s ? "btn-primary" : "btn-light border"}`} onClick={() => setStatus(s)}>{cap(s)}</button>
          ))}
        </div>
        <ErrorAlert error={list.error ?? restore.error} />
        {list.isLoading ? <Loading /> : list.data?.items.length === 0 ? <p className="text-secondary small mb-0">None.</p> : (
          <ul className="list-group list-group-flush">
            {list.data?.items.map((s) => (
              <li key={s.id} className="list-group-item px-0 d-flex flex-wrap gap-3 align-items-center">
                <div className="flex-grow-1" style={{ minWidth: 220 }}>
                  <div className="fw-semibold">{s.text}</div>
                  <div className="small text-muted-2">{s.profile_code} · {cap(s.category)} {s.published_at && `· published ${date(s.published_at)}`}{s.removed_reason && ` · removed: ${s.removed_reason}`}</div>
                </div>
                {s.status === "published" ? <button className="btn btn-sm btn-outline-danger" onClick={() => setTarget(s)}>Remove</button>
                  : <button className="btn btn-sm btn-outline-secondary" disabled={restore.isPending} onClick={() => restore.mutate(s.id)}>Restore</button>}
              </li>
            ))}
          </ul>
        )}
      </div>
      <Modal show={!!target} title="Remove summary" onClose={() => setTarget(null)}
        footer={<><button className="btn btn-light" onClick={() => setTarget(null)}>Cancel</button>
          <button className="btn btn-danger" disabled={remove.isPending || reason.trim().length < 3} onClick={() => remove.mutate()}>{remove.isPending && <Spin />}Remove</button></>}>
        <ErrorAlert error={remove.error} />
        <p className="small">“{target?.text}” will disappear from search. The owner sees your reason.</p>
        <label className="form-label" htmlFor="rr">Reason</label>
        <input id="rr" className="form-control" value={reason} onChange={(e) => setReason(e.target.value)} />
      </Modal>
    </div>
  );
}
