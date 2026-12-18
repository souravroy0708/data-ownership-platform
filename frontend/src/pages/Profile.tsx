import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import type { User } from "@/api/types";
import { useAuth } from "@/auth/AuthContext";
import { useToast } from "@/components/Toast";
import { ErrorAlert, PageHeader, Spin } from "@/components/ui";

export default function Profile() {
  const { user, setUser, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    display_name: user!.display_name,
    organisation: user!.organisation ?? "",
    is_owner: user!.is_owner,
    is_requester: user!.is_requester,
  });
  const save = useMutation({
    mutationFn: async () => (await api.patch<User>("/me", form)).data,
    onSuccess: (u) => { setUser(u); toast("Profile saved"); },
  });
  const logoutAll = useMutation({
    mutationFn: async () => api.post("/auth/logout-all"),
    onSuccess: async () => { await logout(); navigate("/login"); },
  });
  return (
    <div className="container-xl" style={{ maxWidth: 720 }}>
      <PageHeader title="Profile & roles" subtitle={user!.email} />
      <form className="card mb-4" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }}>
        <div className="card-body p-4">
          <ErrorAlert error={save.error} />
          <div className="mb-3">
            <label className="form-label" htmlFor="pn">Name</label>
            <input id="pn" className="form-control" value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />
            <div className="form-text">Private. Summaries that contain your name are blocked.</div>
          </div>
          <div className="mb-3">
            <label className="form-label" htmlFor="po">Organisation type (shown to owners when you request data)</label>
            <input id="po" className="form-control" value={form.organisation} onChange={(e) => setForm({ ...form, organisation: e.target.value })} />
          </div>
          <div className="form-check form-switch mb-2">
            <input className="form-check-input" type="checkbox" id="ro" checked={form.is_owner} onChange={(e) => setForm({ ...form, is_owner: e.target.checked })} />
            <label className="form-check-label" htmlFor="ro">Data owner <span className="text-muted-2">· profile code {user!.owner_code}</span></label>
          </div>
          <div className="form-check form-switch">
            <input className="form-check-input" type="checkbox" id="rr" checked={form.is_requester} onChange={(e) => setForm({ ...form, is_requester: e.target.checked })} />
            <label className="form-check-label" htmlFor="rr">Requester <span className="text-muted-2">· requester code {user!.requester_code}</span></label>
          </div>
        </div>
        <div className="card-footer bg-white p-3 d-flex justify-content-end">
          <button className="btn btn-primary" disabled={save.isPending}>{save.isPending && <Spin />}Save</button>
        </div>
      </form>
      <div className="card">
        <div className="card-body d-flex flex-wrap justify-content-between align-items-center gap-3">
          <div><div className="fw-semibold">Sign out everywhere</div><div className="small text-secondary">Ends every session on every device.</div></div>
          <button className="btn btn-outline-danger" disabled={logoutAll.isPending} onClick={() => logoutAll.mutate()}>Sign out all devices</button>
        </div>
      </div>
    </div>
  );
}
