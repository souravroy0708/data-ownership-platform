import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "@/api/client";
import type { OwnerOverview, RecordListItem } from "@/api/types";
import { Empty, ErrorAlert, PageHeader, SkeletonList } from "@/components/ui";
import { CATEGORY_ICON, cap, money, relative } from "@/lib/format";
import { purposeLabel, useCatalog, useLimits } from "@/lib/queries";

export default function Vault() {
  const records = useQuery({
    queryKey: ["records"],
    queryFn: async () => (await api.get<RecordListItem[]>("/vault/records")).data,
  });
  const overview = useQuery({
    queryKey: ["overview"],
    queryFn: async () => (await api.get<OwnerOverview>("/overview")).data,
    refetchInterval: 30_000,
  });
  const limits = useLimits();
  const catalog = useCatalog();
  const published = records.data?.filter((r) => r.summary_status === "published") ?? [];

  return (
    <div className="container-xl">
      <PageHeader
        title="My vault"
        subtitle="Every record is encrypted with its own key. Only summaries you publish are searchable."
        actions={
          <Link to="/vault/new" className="btn btn-primary">
            <i className="bi bi-plus-lg me-1" /> Add record
          </Link>
        }
      />
      {overview.data && overview.data.awaiting_approval > 0 && (
        <Link to="/requests/incoming" className="alert alert-warning d-flex align-items-center gap-3 text-reset mb-4 attention">
          <i className="bi bi-bell-fill fs-4 text-warning" />
          <div className="flex-grow-1">
            <div className="fw-semibold">
              {overview.data.awaiting_approval} request{overview.data.awaiting_approval > 1 ? "s" : ""} waiting for your approval
            </div>
            <div className="small">Your agent agreed terms inside your limits. Nothing opens until you approve.</div>
          </div>
          <span className="btn btn-sm btn-warning">Review</span>
        </Link>
      )}
      {overview.data && (
        <div className="row g-3 mb-4">
          {([
            ["bi-safe2", "Records", overview.data.records, `${overview.data.published} published`, "/vault"],
            ["bi-chat-dots", "Negotiating", overview.data.negotiating, "your agent is handling these", "/requests/incoming"],
            ["bi-shield-check", "With access now", overview.data.active_access, "you can stop any time", "/access"],
            ["bi-eye", "Views this week", overview.data.views_7d, "every view is logged", "/history"],
          ] as [string, string, number, string, string][]).map(([icon, label, value, hint, to]) => (
            <div className="col-6 col-lg-3" key={label}>
              <Link to={to} className="card stat card-hover text-reset h-100">
                <div className="card-body py-3 d-flex gap-3 align-items-center">
                  <span className="feature-icon d-none d-sm-inline-flex flex-shrink-0"><i className={`bi ${icon}`} /></span>
                  <div className="min-w-0">
                    <div className="value lh-1">{value}</div>
                    <div className="label">{label}</div>
                    <div className="small text-muted-2 d-none d-md-block text-truncate">{hint}</div>
                  </div>
                </div>
              </Link>
            </div>
          ))}
        </div>
      )}
      <div className="row g-4">
        <div className="col-lg-8">
          {records.isLoading && <SkeletonList />}
          <ErrorAlert error={records.error} />
          {records.data?.length === 0 && (
            <div className="card">
              <Empty icon="bi-safe2" title="Your vault is empty">
                <p>Add your first record, then publish a short summary so requesters can find it.</p>
                <Link to="/vault/new" className="btn btn-primary btn-sm">
                  Add record
                </Link>
              </Empty>
            </div>
          )}
          <div className="d-grid gap-3">
            {records.data?.map((r) => (
              <Link key={r.id} to={`/vault/${r.id}`} className="card card-hover text-reset">
                <div className="card-body d-flex flex-column flex-md-row gap-3 align-items-md-center">
                  <div className="d-flex gap-3 align-items-center flex-grow-1" style={{ minWidth: 0 }}>
                    <span className="feature-icon flex-shrink-0">
                      <i className={`bi ${CATEGORY_ICON[r.category] ?? "bi-file-earmark"}`} />
                    </span>
                    <div style={{ minWidth: 0 }}>
                      <div className="fw-semibold text-truncate">{r.label}</div>
                      <div className="small text-muted-2 text-truncate">
                        {cap(r.category)} · {r.file_count} file{r.file_count === 1 ? "" : "s"} · updated{" "}
                        {relative(r.updated_at)}
                      </div>
                    </div>
                  </div>
                  <div className="d-flex flex-wrap flex-md-nowrap gap-2 align-items-center flex-shrink-0">
                    <span className="pill pill-success">
                      <i className="bi bi-lock-fill" /> Encrypted
                    </span>
                    {r.summary_status === "published" ? (
                      <span className="pill pill-primary">Summary published</span>
                    ) : r.summary_status === "removed" ? (
                      <span className="pill pill-danger">Removed by admin</span>
                    ) : (
                      <span className="pill">{r.summary_status === "draft" ? "Draft summary" : "Not published"}</span>
                    )}
                    {r.active_access > 0 && (
                      <span className="pill pill-warning">
                        <i className="bi bi-eye" /> {r.active_access} with access
                      </span>
                    )}
                    <span className="btn btn-sm btn-outline-primary">Edit</span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        </div>

        <div className="col-lg-4">
          <div className="sticky-side d-grid gap-3">
            <div className="card">
              <div className="card-body">
                <div className="section-title">What others see</div>
                {published.length === 0 ? (
                  <p className="text-secondary small mb-0">Nothing is public yet. Publish a summary to be found.</p>
                ) : (
                  <ul className="list-unstyled mb-2 d-grid gap-2">
                    {published.map((r) => (
                      <li key={r.id} className="small">
                        <i className="bi bi-globe2 me-2 text-primary" />
                        {r.summary_text}
                      </li>
                    ))}
                  </ul>
                )}
                <p className="text-muted-2 small mb-0 mt-2">Your name and the data stay hidden.</p>
              </div>
            </div>
            <div className="card">
              <div className="card-body">
                <div className="d-flex justify-content-between align-items-center">
                  <div className="section-title mb-0">My limits</div>
                  <Link to="/limits" className="small">
                    Change
                  </Link>
                </div>
                {limits.data && (
                  <dl className="kv small mt-2">
                    <div>
                      <dt>Minimum price</dt>
                      <dd>{money(limits.data.min_price, limits.data.currency)}</dd>
                    </div>
                    <div>
                      <dt>Purposes</dt>
                      <dd>{limits.data.allowed_purposes.map((p) => purposeLabel(catalog.data, p)).join(", ")}</dd>
                    </div>
                    <div>
                      <dt>Longest access</dt>
                      <dd>{limits.data.max_days} days</dd>
                    </div>
                  </dl>
                )}
                <p className="text-muted-2 small mb-0">Your AI agent can never agree to terms outside these.</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
