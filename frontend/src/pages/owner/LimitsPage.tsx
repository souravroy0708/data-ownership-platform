import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { Limits } from "@/api/types";
import { useToast } from "@/components/Toast";
import { ErrorAlert, Loading, PageHeader, Spin } from "@/components/ui";
import { useCatalog, useLimits } from "@/lib/queries";

export default function LimitsPage() {
  const limits = useLimits();
  const catalog = useCatalog();
  const qc = useQueryClient();
  const toast = useToast();
  const [form, setForm] = useState<Limits | null>(null);
  useEffect(() => {
    if (limits.data && !form) setForm(limits.data);
  }, [limits.data, form]);

  const save = useMutation({
    mutationFn: async (data: Limits) => (await api.put<Limits>("/me/limits", data)).data,
    onSuccess: (d) => {
      qc.setQueryData(["limits"], d);
      toast("Limits saved. Your agent uses them from the next message.");
    },
  });

  if (!form || !catalog.data) return <Loading />;
  const toggle = (p: string) =>
    setForm({ ...form, allowed_purposes: form.allowed_purposes.includes(p) ? form.allowed_purposes.filter((x) => x !== p) : [...form.allowed_purposes, p] });

  return (
    <div className="container-xl" style={{ maxWidth: 760 }}>
      <PageHeader title="My agent's limits" subtitle="Your AI agent negotiates inside these limits. Program code checks every offer against them, whatever a requester writes." />
      <form className="card" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(form); }}>
        <div className="card-body p-4">
          <ErrorAlert error={save.error} />
          <div className="row g-3">
            <div className="col-sm-4">
              <label className="form-label" htmlFor="ccy">Currency</label>
              <select id="ccy" className="form-select" value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value })}>
                {["GBP", "USD", "EUR", "INR"].map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
            <div className="col-sm-4">
              <label className="form-label" htmlFor="min">Minimum price</label>
              <input id="min" type="number" min={0} step="0.01" className="form-control" required value={form.min_price}
                onChange={(e) => setForm({ ...form, min_price: Number(e.target.value) })} />
              <div className="form-text">Never revealed to requesters.</div>
            </div>
            <div className="col-sm-4">
              <label className="form-label" htmlFor="target">Opening price</label>
              <input id="target" type="number" min={0} step="0.01" className="form-control" value={form.target_price ?? ""}
                placeholder="Auto" onChange={(e) => setForm({ ...form, target_price: e.target.value === "" ? null : Number(e.target.value) })} />
              <div className="form-text">Where the agent starts.</div>
            </div>
            <div className="col-sm-6">
              <label className="form-label" htmlFor="days">Longest access (days)</label>
              <input id="days" type="number" min={1} max={365} className="form-control" required value={form.max_days}
                onChange={(e) => setForm({ ...form, max_days: Number(e.target.value) })} />
            </div>
            <div className="col-12">
              <span className="form-label d-block">Allowed purposes</span>
              <div className="d-flex flex-wrap gap-2">
                {catalog.data.purposes.map((p) => {
                  const on = form.allowed_purposes.includes(p.key);
                  return (
                    <button type="button" key={p.key} onClick={() => toggle(p.key)}
                      className={`btn btn-sm ${on ? "btn-primary" : "btn-outline-secondary"}`} aria-pressed={on}>
                      {on && <i className="bi bi-check2 me-1" />}{p.label}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
        <div className="card-footer bg-white p-3 d-flex justify-content-end">
          <button className="btn btn-primary" disabled={save.isPending || form.allowed_purposes.length === 0}>
            {save.isPending && <Spin />}Save limits
          </button>
        </div>
      </form>
    </div>
  );
}
