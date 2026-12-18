import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { Activity, Page } from "@/api/types";
import { relative } from "@/lib/format";
import { Empty, ErrorAlert, Loading, PageHeader } from "@/components/ui";

export const EVENT_ICON: Record<string, string> = {
  request_created: "bi-envelope-paper",
  offer: "bi-chat-left-text",
  agent_proposal: "bi-robot",
  owner_counter: "bi-arrow-left-right",
  reopened: "bi-arrow-repeat",
  terms_accepted: "bi-hand-thumbs-up",
  approved: "bi-check2-circle",
  declined: "bi-x-circle",
  withdrawn: "bi-arrow-counterclockwise",
  expired: "bi-clock-history",
  access_stopped: "bi-slash-circle",
  record_viewed: "bi-eye",
  file_viewed: "bi-file-earmark-text",
  access_denied: "bi-shield-x",
  record_created: "bi-plus-circle",
  record_updated: "bi-pencil",
  record_deleted: "bi-trash",
  file_added: "bi-paperclip",
  summary_published: "bi-globe2",
  summary_unpublished: "bi-eye-slash",
  summary_removed: "bi-flag",
};

const FILTERS: [string, string][] = [
  ["", "Everything"],
  ["request_created,offer,terms_accepted,reopened,withdrawn,expired", "Requests & offers"],
  ["agent_proposal,owner_counter", "Agent & counters"],
  ["approved,declined,access_stopped", "Decisions"],
  ["record_viewed,file_viewed,access_denied", "Views"],
  ["record_created,record_updated,record_deleted,file_added,summary_published,summary_unpublished,summary_removed", "My vault"],
];

function dayLabel(iso: string): string {
  const d = new Date(iso);
  const today = new Date();
  const y = new Date(today);
  y.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return "Today";
  if (d.toDateString() === y.toDateString()) return "Yesterday";
  return d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
}

export function Timeline({ items, grouped = false, timeOnly = false }: { items: Activity[]; grouped?: boolean; timeOnly?: boolean }) {
  if (grouped) {
    const groups: [string, Activity[]][] = [];
    for (const e of items) {
      const label = dayLabel(e.created_at);
      const last = groups[groups.length - 1];
      if (last && last[0] === label) last[1].push(e);
      else groups.push([label, [e]]);
    }
    return (
      <>
        {groups.map(([label, list]) => (
          <section key={label} className="mb-2">
            <h2 className="small-caps pt-3 mb-0">{label}</h2>
            <Timeline items={list} timeOnly />
          </section>
        ))}
      </>
    );
  }
  return (
    <ul className="timeline">
      {items.map((e) => (
        <li key={e.id}>
          <span className="t-icon"><i className={`bi ${EVENT_ICON[e.event_type] ?? "bi-dot"}`} /></span>
          <div className="flex-grow-1 min-w-0">
            <div>{e.detail}</div>
            <div className="small text-muted-2">
              {timeOnly ? new Date(e.created_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) : relative(e.created_at)} · {e.actor_label}
              {e.request_id && <> · <Link to={`/requests/${e.request_id}`} aria-label={`Open request: ${e.detail}`}>request</Link></>}
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function History() {
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(1);
  const q = useQuery({
    queryKey: ["history", filter, page],
    queryFn: async () =>
      (await api.get<Page<Activity>>("/history", { params: { event_type: filter || undefined, page, page_size: 30 } })).data,
    placeholderData: (prev) => prev,
  });
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / q.data.page_size)) : 1;
  return (
    <div className="container-xl" style={{ maxWidth: 900 }}>
      <PageHeader title="History" subtitle="Every request, offer, approval and view of your data." />
      <div className="d-flex flex-nowrap overflow-auto gap-2 mb-3 pb-1">
        {FILTERS.map(([k, l]) => (
          <button key={k} className={`btn btn-sm ${filter === k ? "btn-primary" : "btn-light border"}`}
            onClick={() => { setFilter(k); setPage(1); }}>{l}</button>
        ))}
      </div>
      <ErrorAlert error={q.error} />
      {q.isLoading ? <Loading /> : (
        <div className="card"><div className="card-body py-1">
          {q.data?.items.length === 0 ? <Empty icon="bi-clock-history" title="No activity yet" /> : <Timeline grouped items={q.data?.items ?? []} />}
        </div></div>
      )}
      {pages > 1 && (
        <div className="d-flex justify-content-between align-items-center mt-3">
          <button className="btn btn-light border" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Newer</button>
          <span className="small text-secondary">Page {page} of {pages}</span>
          <button className="btn btn-light border" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>Older</button>
        </div>
      )}
    </div>
  );
}
