import { useRef, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { AccessRequest, Page, SearchResult } from "@/api/types";
import { useToast } from "@/components/Toast";
import { Empty, ErrorAlert, Highlight, Modal, PageHeader, SkeletonList, Spin } from "@/components/ui";
import { CATEGORY_ICON, cap } from "@/lib/format";
import { useCatalog } from "@/lib/queries";
import { newIdempotencyKey, useSingleFlight } from "@/lib/useSingleFlight";

export default function Search() {
  const catalog = useCatalog();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const [showFilters, setShowFilters] = useState(false);
  const [target, setTarget] = useState<SearchResult | null>(null);
  const filters = {
    q: params.get("q") || undefined,
    category: params.get("category") || undefined,
    country: params.get("country") || undefined,
    industry: params.get("industry") || undefined,
    min_years: params.get("min_years") || undefined,
    page: Number(params.get("page") || 1),
  };
  const results = useQuery({
    queryKey: ["search", filters],
    queryFn: async () => (await api.get<Page<SearchResult>>("/search", { params: filters })).data,
    placeholderData: keepPreviousData,
  });
  const setFilter = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    next.delete("page");
    setParams(next);
  };
  const pages = results.data ? Math.max(1, Math.ceil(results.data.total / results.data.page_size)) : 1;
  const activeFilters = ["category", "country", "industry", "min_years"].filter((k) => params.get(k)).length;

  const filterPanel = (
    <div className="d-grid gap-2">
      <select className="form-select" aria-label="Category" value={filters.category ?? ""} onChange={(e) => setFilter("category", e.target.value)}>
        <option value="">Category: any</option>
        {catalog.data?.categories.map((c) => <option key={c.key} value={c.key}>Category: {c.label}</option>)}
      </select>
      <select className="form-select" aria-label="Country" value={filters.country ?? ""} onChange={(e) => setFilter("country", e.target.value)}>
        <option value="">Country: any</option>
        {catalog.data?.countries.map((c) => <option key={c} value={c}>Country: {c}</option>)}
      </select>
      <select className="form-select" aria-label="Industry" value={filters.industry ?? ""} onChange={(e) => setFilter("industry", e.target.value)}>
        <option value="">Industry: any</option>
        {catalog.data?.industries.map((c) => <option key={c} value={c}>Industry: {c}</option>)}
      </select>
      <select className="form-select" aria-label="Period" value={filters.min_years ?? ""} onChange={(e) => setFilter("min_years", e.target.value)}>
        <option value="">Period: any</option>
        {[1, 3, 5, 10].map((n) => <option key={n} value={n}>Period: {n} years or more</option>)}
      </select>
      {activeFilters > 0 && <button className="btn btn-link btn-sm" onClick={() => setParams(q ? { q } : {})}>Clear filters</button>}
    </div>
  );

  return (
    <div className="container-xl">
      <PageHeader title="Search data" subtitle="Results show public summaries and a profile code, never the owner's name or data." />
      <div className="row g-4">
        <div className="col-lg-3 d-none d-lg-block">
          <div className="sticky-side"><div className="section-title">Filters</div>{filterPanel}</div>
        </div>
        <div className="col-lg-9">
          <form className="d-flex gap-2 mb-3" onSubmit={(e: FormEvent) => { e.preventDefault(); setFilter("q", q.trim()); }}>
            <div className="input-group">
              <span className="input-group-text bg-white d-none d-sm-flex"><i className="bi bi-search" /></span>
              <input className="form-control form-control-lg" placeholder="e.g. salary history software" value={q}
                maxLength={200} onChange={(e) => setQ(e.target.value)} aria-label="Search summaries" />
            </div>
            <button className="btn btn-primary px-4">Search</button>
            <button type="button" className="btn btn-light border d-lg-none position-relative" aria-label="Filters" onClick={() => setShowFilters(true)}>
              <i className="bi bi-funnel" />
              {activeFilters > 0 && <span className="position-absolute top-0 start-100 translate-middle badge rounded-pill bg-primary">{activeFilters}</span>}
            </button>
          </form>
          <ErrorAlert error={results.error} />
          {results.isLoading ? <SkeletonList rows={4} /> : (
            <>
              <div className="small text-secondary mb-2">{results.data?.total ?? 0} result{results.data?.total === 1 ? "" : "s"}</div>
              {results.data?.items.length === 0 && (
                <div className="card"><Empty icon="bi-search" title="No matching summaries">
                  <p>Try fewer words or clear the filters. Popular searches:</p>
                  <div className="d-flex flex-wrap gap-2 justify-content-center">
                    {["salary history", "work experience", "degree", "income"].map((t) => (
                      <button key={t} className="btn btn-sm btn-light border rounded-pill" onClick={() => { setQ(t); setParams({ q: t }); }}>{t}</button>
                    ))}
                  </div>
                </Empty></div>
              )}
              <div className="d-grid gap-2" style={{ opacity: results.isFetching ? 0.6 : 1 }}>
                {results.data?.items.map((r) => (
                  <div key={r.summary_id} className="card card-hover">
                    <div className="card-body d-flex flex-column flex-sm-row gap-3 align-items-sm-center">
                      <div className="d-flex gap-3 align-items-start flex-grow-1" style={{ minWidth: 0 }}>
                        <span className="feature-icon flex-shrink-0"><i className={`bi ${CATEGORY_ICON[r.category]}`} /></span>
                        <div style={{ minWidth: 0 }}>
                          <div className="fw-semibold"><Highlight text={`${r.title}${r.years ? `, ${r.years} years` : ""}`} query={filters.q} /></div>
                          <div className="small text-muted-2">
                            Profile {r.profile_code}. {[r.industry, r.country].filter(Boolean).join(", ")}. Self-declared
                          </div>
                          <div className="small text-secondary mt-1 d-none d-md-block"><Highlight text={r.text} query={filters.q} /></div>
                        </div>
                      </div>
                      <button className="btn btn-primary flex-shrink-0" onClick={() => setTarget(r)}>Request access</button>
                    </div>
                  </div>
                ))}
              </div>
              {pages > 1 && (
                <div className="d-flex justify-content-between align-items-center mt-3">
                  <button className="btn btn-light border" disabled={filters.page <= 1} onClick={() => setFilter("page", String(filters.page - 1))}>Previous</button>
                  <span className="small text-secondary">Page {filters.page} of {pages}</span>
                  <button className="btn btn-light border" disabled={filters.page >= pages} onClick={() => setFilter("page", String(filters.page + 1))}>Next</button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
      <Modal show={showFilters} title="Filters" onClose={() => setShowFilters(false)}
        footer={<button className="btn btn-primary w-100" onClick={() => setShowFilters(false)}>Show results</button>}>{filterPanel}</Modal>
      {target && <RequestModal result={target} onClose={() => setTarget(null)} />}
    </div>
  );
}

function RequestModal({ result, onClose }: { result: SearchResult; onClose: () => void }) {
  const catalog = useCatalog();
  const navigate = useNavigate();
  const toast = useToast();
  const [form, setForm] = useState({ scope: "record", purpose: "research", requested_days: "30", offered_price: "", purpose_note: "" });
  const [touched, setTouched] = useState(false);
  const once = useSingleFlight();
  const idemKey = useRef(newIdempotencyKey());
  // Checked here first, with plain messages beside each field; the server checks again.
  const daysNum = Number(form.requested_days);
  const daysError = form.requested_days.trim() === "" ? "Enter the number of days."
    : !Number.isInteger(daysNum) || daysNum < 1 ? "Enter at least 1 day."
    : daysNum > 365 ? "Access can be at most 365 days." : "";
  const offerNum = Number(form.offered_price);
  const offerError = form.offered_price === "" ? "" : Number.isNaN(offerNum) ? "Enter an amount, or leave it empty."
    : offerNum < 0 ? "Your offer can't be negative." : offerNum > 1_000_000 ? "Your offer can be at most 1,000,000." : "";
  const submit = () => { setTouched(true); if (!daysError && !offerError) once(() => create.mutateAsync()); };
  const create = useMutation({
    mutationFn: async () => (await api.post<AccessRequest>("/requests", {
      summary_id: result.summary_id, scope: form.scope, purpose: form.purpose, requested_days: daysNum,
      offered_price: form.offered_price === "" ? null : Number(form.offered_price), purpose_note: form.purpose_note || null,
    }, { headers: { "Idempotency-Key": idemKey.current } })).data,
    onSuccess: (r) => { toast("Request sent. The owner's agent has replied."); navigate(`/requests/${r.id}`); },
  });
  return (
    <Modal show title="Request access" onClose={onClose}
      footer={<><button className="btn btn-light" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" disabled={create.isPending} onClick={submit}>{create.isPending && <Spin />}Send request</button></>}>
      <div className="rounded-3 p-3 mb-3" style={{ background: "#f1f4fb" }}>
        <div className="fw-semibold">{result.text}</div>
        <div className="small text-muted-2">Profile {result.profile_code} · {cap(result.category)} · Self-declared</div>
      </div>
      <ErrorAlert error={create.error} />
      <span className="form-label d-block">What do you need?</span>
      <div className="d-grid gap-2 mb-3">
        {[["record", "This record only"], ["category", `All ${result.category} records of this profile`], ["profile", "The full profile"]].map(([k, l]) => (
          <label key={k} className={`role-option d-flex gap-2 align-items-center py-2 ${form.scope === k ? "checked" : ""}`}>
            <input type="radio" className="form-check-input m-0" name="scope" value={k} aria-label={l} checked={form.scope === k} onChange={() => setForm({ ...form, scope: k })} />
            <span className="small fw-medium">{l}</span>
          </label>
        ))}
      </div>
      <div className="row g-3">
        <div className="col-sm-6">
          <label className="form-label" htmlFor="purpose">Purpose</label>
          <select id="purpose" className="form-select" value={form.purpose} onChange={(e) => setForm({ ...form, purpose: e.target.value })}>
            {catalog.data?.purposes.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
          </select>
        </div>
        <div className="col-sm-3 col-6">
          <label className="form-label" htmlFor="rdays">Days</label>
          <input id="rdays" type="number" inputMode="numeric" min={1} max={365}
            className={`form-control ${touched && daysError ? "is-invalid" : ""}`} value={form.requested_days}
            aria-invalid={touched && !!daysError} aria-describedby="rdays-err"
            onChange={(e) => setForm({ ...form, requested_days: e.target.value })} />
          {touched && daysError && <div id="rdays-err" className="invalid-feedback">{daysError}</div>}
        </div>
        <div className="col-sm-3 col-6">
          <label className="form-label" htmlFor="offer">Your offer <span className="text-secondary fw-normal">(optional)</span></label>
          <input id="offer" type="number" inputMode="decimal" min={0} step="0.01" placeholder="£"
            className={`form-control ${touched && offerError ? "is-invalid" : ""}`} value={form.offered_price}
            aria-invalid={touched && !!offerError} aria-describedby="offer-err"
            onChange={(e) => setForm({ ...form, offered_price: e.target.value })} />
          {touched && offerError && <div id="offer-err" className="invalid-feedback">{offerError}</div>}
        </div>
        <div className="col-12">
          <label className="form-label" htmlFor="note">How you will use it <span className="text-secondary fw-normal">(optional)</span></label>
          <textarea id="note" className="form-control" rows={2} maxLength={1000} value={form.purpose_note}
            onChange={(e) => setForm({ ...form, purpose_note: e.target.value })} />
        </div>
      </div>
      <p className="small text-muted-2 mt-3 mb-0"><i className="bi bi-info-circle me-1" />No money moves in Phase 1. Agreed prices are recorded only.</p>
    </Modal>
  );
}
