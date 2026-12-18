import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { AccessRequest } from "@/api/types";
import { OPEN, RequestList } from "@/components/RequestList";
import { Empty, ErrorAlert, PageHeader, SkeletonList } from "@/components/ui";

export default function Outgoing() {
  const q = useQuery({
    queryKey: ["requests", "outgoing"],
    queryFn: async () => (await api.get<AccessRequest[]>("/requests/outgoing")).data,
    refetchInterval: 20_000,
  });
  const open = q.data?.filter((r) => OPEN.includes(r.status)) ?? [];
  const closed = q.data?.filter((r) => !OPEN.includes(r.status)) ?? [];
  return (
    <div className="container-xl" style={{ maxWidth: 960 }}>
      <PageHeader title="My requests" subtitle="Negotiate with each owner's AI agent. The owner makes the final decision."
        actions={<Link to="/search" className="btn btn-primary"><i className="bi bi-search me-1" />Find data</Link>} />
      {q.isLoading && <SkeletonList />}
      <ErrorAlert error={q.error} />
      {q.data?.length === 0 && <div className="card"><Empty icon="bi-send" title="No requests yet">Search summaries and request access to start.</Empty></div>}
      {open.length > 0 && (<><div className="section-title">Open</div><RequestList items={open} viewer="requester" /></>)}
      {closed.length > 0 && (<><div className="section-title mt-4">Decided</div><RequestList items={closed} viewer="requester" /></>)}
    </div>
  );
}
