import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { Grant } from "@/api/types";
import { useToast } from "@/components/Toast";
import { Empty, ErrorAlert, ExpiryBar, Loading, Modal, PageHeader, Spin } from "@/components/ui";
import { date, daysLeft } from "@/lib/format";
import { useSingleFlight } from "@/lib/useSingleFlight";

export function useStopAccess() {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: async (grantId: string) => (await api.post<Grant>(`/access/grants/${grantId}/stop`)).data,
    onSuccess: (g) => {
      qc.invalidateQueries({ queryKey: ["grants"] });
      qc.invalidateQueries({ queryKey: ["requests"] });
      qc.invalidateQueries({ queryKey: ["history"] });
      toast(`${g.requester_code} can no longer open ${g.subject}`);
    },
  });
}

export function GrantRow({ g, onStop }: { g: Grant; onStop?: (g: Grant) => void }) {
  return (
    <div className="d-flex flex-wrap align-items-center gap-3 py-3 border-bottom">
      <div className="flex-grow-1" style={{ minWidth: 180 }}>
        <div className="fw-semibold">
          {g.requester_code}
          {g.requester_org && <span className="text-muted-2 fw-normal">, {g.requester_org}</span>}
        </div>
        <div className="small text-muted-2">
          {g.subject} ·{" "}
          {g.active ? `ends ${date(g.expires_at)} (${daysLeft(g.expires_at)} days left)` : g.revoked_at ? `stopped ${date(g.revoked_at)}` : `ended ${date(g.expires_at)}`}
        </div>
        {g.active && <ExpiryBar start={g.created_at} end={g.expires_at} />}
      </div>
      <Link to={`/requests/${g.request_id}`} className="btn btn-sm btn-link">Details</Link>
      {g.active && onStop && (
        <button className="btn btn-sm btn-outline-danger" onClick={() => onStop(g)}>Stop access</button>
      )}
    </div>
  );
}

export default function AccessPage() {
  const [showAll, setShowAll] = useState(false);
  const [confirm, setConfirm] = useState<Grant | null>(null);
  const q = useQuery({
    queryKey: ["grants", "owner", showAll],
    queryFn: async () => (await api.get<Grant[]>("/access/current", { params: { active_only: !showAll } })).data,
  });
  const stop = useStopAccess();
  const once = useSingleFlight();
  return (
    <div className="container-xl" style={{ maxWidth: 900 }}>
      <PageHeader title="Who has access now" subtitle="Access ends on its expiry date, or the moment you stop it."
        actions={
          <div className="form-check form-switch">
            <input className="form-check-input" type="checkbox" id="all" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
            <label className="form-check-label" htmlFor="all">Show ended access</label>
          </div>
        } />
      <ErrorAlert error={q.error ?? stop.error} />
      {q.isLoading ? <Loading /> : (
        <div className="card"><div className="card-body py-0">
          {q.data?.length === 0 && <Empty icon="bi-shield-check" title="No one has access">Approved requests appear here.</Empty>}
          {q.data?.map((g) => <GrantRow key={g.id} g={g} onStop={setConfirm} />)}
        </div></div>
      )}
      <Modal show={!!confirm} title="Stop access?" onClose={() => setConfirm(null)}
        footer={<>
          <button className="btn btn-light" onClick={() => setConfirm(null)}>Cancel</button>
          <button className="btn btn-danger" disabled={stop.isPending}
            onClick={() => confirm && once(() => stop.mutateAsync(confirm.id).finally(() => setConfirm(null)))}>
            {stop.isPending && <Spin />}Stop access now
          </button>
        </>}>
        {confirm && <>{confirm.requester_code} will no longer be able to open <strong>{confirm.subject}</strong>. The next attempt fails.</>}
        <p className="small text-secondary mt-3 mb-0">Anything they already saw or copied cannot be taken back; the terms of use cover this.</p>
      </Modal>
    </div>
  );
}
