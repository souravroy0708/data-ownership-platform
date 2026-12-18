import { useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import type { User } from "@/api/types";
import { useAuth } from "@/auth/AuthContext";
import { useToast } from "@/components/Toast";
import { ErrorAlert, Modal, PageHeader, Spin } from "@/components/ui";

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
  const [confirmAll, setConfirmAll] = useState(false);
  const name = form.display_name.trim();
  const nameError = name.length < 2 ? "Enter at least 2 characters." : "";
  const roleError = !form.is_owner && !form.is_requester ? "Keep at least one role on." : "";
  const save = useMutation({
    mutationFn: async () => (await api.patch<User>("/me", { ...form, display_name: name })).data,
    onSuccess: (u) => { setUser(u); setForm((f) => ({ ...f, display_name: u.display_name })); toast("Profile saved"); },
  });
  // Any edit clears an old error, so it never stays on screen after the field is fixed.
  const change = (patch: Partial<typeof form>) => { setForm((f) => ({ ...f, ...patch })); if (save.error) save.reset(); };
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
            <input id="pn" className={`form-control ${nameError ? "is-invalid" : ""}`} maxLength={120} value={form.display_name}
              aria-invalid={!!nameError} aria-describedby="pn-err" onChange={(e) => change({ display_name: e.target.value })} />
            {nameError && <div id="pn-err" className="invalid-feedback">{nameError}</div>}
            <div className="form-text text-end">{form.display_name.length}/120</div>
            <div className="form-text">Private. Summaries that contain your name are blocked.</div>
          </div>
          <div className="mb-3">
            <label className="form-label" htmlFor="po">Organisation type (shown to owners when you request data)</label>
            <input id="po" className="form-control" value={form.organisation} maxLength={160} onChange={(e) => change({ organisation: e.target.value })} />
          </div>
          <div className="form-check form-switch mb-2">
            <input className="form-check-input" type="checkbox" id="ro" checked={form.is_owner} onChange={(e) => change({ is_owner: e.target.checked })} />
            <label className="form-check-label" htmlFor="ro">Data owner <span className="text-muted-2">· profile code {user!.owner_code}</span></label>
          </div>
          <div className="form-check form-switch">
            <input className="form-check-input" type="checkbox" id="rr" checked={form.is_requester} onChange={(e) => change({ is_requester: e.target.checked })} />
            <label className="form-check-label" htmlFor="rr">Requester <span className="text-muted-2">· requester code {user!.requester_code}</span></label>
          </div>
        </div>
        <div className="card-footer bg-white p-3 d-flex justify-content-end">
          {roleError && <span className="text-danger small me-auto align-self-center">{roleError}</span>}
          <button className="btn btn-primary" disabled={save.isPending || !!nameError || !!roleError}>{save.isPending && <Spin />}Save</button>
        </div>
      </form>
      <div className="card">
        <div className="card-body d-flex flex-wrap justify-content-between align-items-center gap-3">
          <div><div className="fw-semibold">Sign out everywhere</div><div className="small text-secondary">Ends every session on every device.</div></div>
          <button className="btn btn-outline-danger" disabled={logoutAll.isPending} onClick={() => setConfirmAll(true)}>Sign out all devices</button>
        </div>
      </div>
      <Modal show={confirmAll} title="Sign out on all devices?" onClose={() => setConfirmAll(false)}
        footer={<>
          <button className="btn btn-light" onClick={() => setConfirmAll(false)}>Cancel</button>
          <button className="btn btn-danger" disabled={logoutAll.isPending} onClick={() => logoutAll.mutate()}>
            {logoutAll.isPending && <Spin />}Sign out everywhere
          </button>
        </>}>
        Every open tab and device, including this one, will be signed out and need to sign in again.
      </Modal>
    </div>
  );
}
