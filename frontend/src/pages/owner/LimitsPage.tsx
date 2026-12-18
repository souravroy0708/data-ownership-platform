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
  // App-styled messages beside each field, checked as you type (the server checks again).
  const errors: Record<string, string> = {};
  if (!Number.isFinite(form.min_price) || form.min_price < 0) errors.min = "Minimum price can't be negative.";
  else if (form.min_price > 1_000_000) errors.min = "Minimum price can be at most 1,000,000.";
  if (form.target_price !== null) {
    if (form.target_price < form.min_price) errors.target = "Opening price can't be below the minimum price.";
    else if (form.target_price > 1_000_000) errors.target = "Opening price can be at most 1,000,000.";
  }
  if (!Number.isInteger(form.max_days) || form.max_days < 1) errors.days = "Enter at least 1 day.";
  else if (form.max_days > 365) errors.days = "Longest access can be at most 365 days.";
  if (form.allowed_purposes.length === 0) errors.purposes = "Choose at least one purpose.";
  const invalid = Object.keys(errors).length > 0;
  const fieldCls = (k: string) => `form-control ${errors[k] ? "is-invalid" : ""}`;
  const toggle = (p: string) =>
    setForm({ ...form, allowed_purposes: form.allowed_purposes.includes(p) ? form.allowed_purposes.filter((x) => x !== p) : [...form.allowed_purposes, p] });

  return (
    <div className="container-xl" style={{ maxWidth: 760 }}>
      <PageHeader title="My agent's limits" subtitle="Your AI agent negotiates inside these limits. Program code checks every offer against them, whatever a requester writes." />
      <form className="card" noValidate onSubmit={(e: FormEvent) => { e.preventDefault(); if (!invalid && !save.isPending) save.mutate(form); }}>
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
              <input id="min" type="number" min={0} step="0.01" className={fieldCls("min")} value={form.min_price}
                aria-invalid={!!errors.min} onChange={(e) => setForm({ ...form, min_price: Number(e.target.value) })} />
              {errors.min ? <div className="invalid-feedback">{errors.min}</div> : <div className="form-text">Never revealed to requesters.</div>}
            </div>
            <div className="col-sm-4">
              <label className="form-label" htmlFor="target">Opening price</label>
              <input id="target" type="number" min={0} step="0.01" className={fieldCls("target")} value={form.target_price ?? ""}
                aria-invalid={!!errors.target} placeholder="Auto"
                onChange={(e) => setForm({ ...form, target_price: e.target.value === "" ? null : Number(e.target.value) })} />
              {errors.target ? <div className="invalid-feedback">{errors.target}</div> : <div className="form-text">Where the agent starts.</div>}
            </div>
            <div className="col-sm-6">
              <label className="form-label" htmlFor="days">Longest access (days)</label>
              <input id="days" type="number" min={1} max={365} className={fieldCls("days")} value={form.max_days}
                aria-invalid={!!errors.days} onChange={(e) => setForm({ ...form, max_days: Number(e.target.value) })} />
              {errors.days && <div className="invalid-feedback">{errors.days}</div>}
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
              {errors.purposes && <div className="text-danger small mt-2">{errors.purposes}</div>}
            </div>
          </div>
        </div>
        <div className="card-footer bg-white p-3 d-flex justify-content-end">
          <button className="btn btn-primary" disabled={save.isPending || invalid}>
            {save.isPending && <Spin />}Save limits
          </button>
        </div>
      </form>
    </div>
  );
}
