import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { Grant } from "@/api/types";
import { Empty, ErrorAlert, ExpiryBar, PageHeader, SkeletonList } from "@/components/ui";
import { date, daysLeft } from "@/lib/format";

export default function Granted() {
  const q = useQuery({
    queryKey: ["grants", "requester"],
    queryFn: async () => (await api.get<Grant[]>("/access/granted")).data,
  });
  return (
    <div className="container-xl" style={{ maxWidth: 960 }}>
      <PageHeader title="Granted data" subtitle="Records owners approved for you. Viewing is on screen only, until access ends." />
      {q.isLoading && <SkeletonList />}
      <ErrorAlert error={q.error} />
      {q.data?.length === 0 && <div className="card"><Empty icon="bi-unlock" title="Nothing granted yet">Approved requests appear here.</Empty></div>}
      <div className="d-grid gap-2">
        {q.data?.map((g) => (
          <div key={g.id} className="card">
            <div className="card-body d-flex flex-wrap gap-3 align-items-center">
              <div className="flex-grow-1" style={{ minWidth: 200 }}>
                <div className="fw-semibold">{g.subject} <span className="text-muted-2 fw-normal">· profile {g.owner_code}</span></div>
                <div className="small text-muted-2">
                  {g.active ? `Access until ${date(g.expires_at)} · ${daysLeft(g.expires_at)} days left`
                    : g.revoked_at ? `Owner stopped access on ${date(g.revoked_at)}` : `Expired on ${date(g.expires_at)}`}
                </div>
                {g.active && <ExpiryBar start={g.created_at} end={g.expires_at} />}
              </div>
              {g.active ? <Link to={`/granted/${g.record_id}`} className="btn btn-success"><i className="bi bi-eye me-1" />View data</Link>
                : <span className="pill">Ended</span>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
