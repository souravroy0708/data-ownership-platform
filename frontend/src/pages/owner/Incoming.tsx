import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { AccessRequest } from "@/api/types";
import { RequestList } from "@/components/RequestList";
import { Empty, ErrorAlert, PageHeader, SkeletonList } from "@/components/ui";

const TABS = [
  ["awaiting_owner", "Needs your approval"],
  ["negotiating", "Negotiating"],
  ["approved,revoked", "Approved"],
  ["declined,expired,withdrawn", "Closed"],
] as const;

export default function Incoming() {
  const [tab, setTab] = useState<string>(TABS[0][0]);
  const q = useQuery({
    queryKey: ["requests", "incoming"],
    queryFn: async () => (await api.get<AccessRequest[]>("/requests/incoming")).data,
    refetchInterval: 20_000,
  });
  const count = (s: string) => q.data?.filter((r) => s.split(",").includes(r.status)).length ?? 0;
  const items = q.data?.filter((r) => tab.split(",").includes(r.status)) ?? [];

  return (
    <div className="container-xl">
      <PageHeader title="Requests" subtitle="Your AI agent negotiates. You make the final decision." />
      <ul className="nav nav-pills gap-1 mb-3 flex-nowrap overflow-auto pb-1">
        {TABS.map(([key, label]) => (
          <li className="nav-item" key={key}>
            <button className={`nav-link text-nowrap ${tab === key ? "active" : ""}`} onClick={() => setTab(key)}>
              {label} <span className={`badge rounded-pill ms-1 ${tab === key ? "text-bg-light" : "text-bg-secondary"}`}>{count(key)}</span>
            </button>
          </li>
        ))}
      </ul>
      {q.isLoading && <SkeletonList />}
      <ErrorAlert error={q.error} />
      {q.data && items.length === 0 && (
        <div className="card"><Empty icon="bi-inbox" title="Nothing here">Requests appear when someone asks for one of your published summaries.</Empty></div>
      )}
      <RequestList items={items} viewer="owner" />
    </div>
  );
}
