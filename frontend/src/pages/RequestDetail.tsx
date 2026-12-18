import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { AccessRequest, Activity, Message, Page } from "@/api/types";
import { useAuth } from "@/auth/AuthContext";
import { useToast } from "@/components/Toast";
import { ErrorAlert, Loading, Modal, PageHeader, Spin, StatusPill } from "@/components/ui";
import { date, daysLeft, money, relative } from "@/lib/format";
import { purposeLabel, useCatalog } from "@/lib/queries";
import { useSingleFlight } from "@/lib/useSingleFlight";
import { GrantRow, useStopAccess } from "./owner/AccessPage";
import { Timeline } from "./owner/History";

const OPEN = ["negotiating", "awaiting_owner"];

export default function RequestDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const q = useQuery({
    queryKey: ["request", id],
    queryFn: async () => (await api.get<AccessRequest>(`/requests/${id}`)).data,
    refetchInterval: (query) => (query.state.data && OPEN.includes(query.state.data.status) ? 5000 : false),
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <div className="container-xl py-4"><ErrorAlert error={q.error ?? new Error("Not found")} /></div>;
  const isOwner = !!user?.is_owner && user.owner_code === q.data.owner_code;
  return isOwner ? <OwnerReview r={q.data} /> : <Negotiation r={q.data} />;
}

function Bubble({ m, mine }: { m: Message; mine: "requester" | "owner" }) {
  const isMe = m.sender === mine;
  const cls = m.sender === "system" ? "system" : isMe ? "me" : m.sender;
  const who = { agent: "Owner's AI agent", owner: "Owner", requester: "Requester", system: "" }[m.sender];
  return (
    <div className={`bubble ${cls}`}>
      {!isMe && who && <div className="who">{who}</div>}
      <div style={{ whiteSpace: "pre-wrap" }}>{m.body}</div>
      <div className="when">{relative(m.created_at)}</div>
    </div>
  );
}

function TermsCard({ r, children }: { r: AccessRequest; children?: React.ReactNode }) {
  const catalog = useCatalog();
  return (
    <div className="card">
      <div className="card-body">
        <div className="section-title">Terms so far</div>
        <dl className="kv small">
          <div><dt>Price</dt><dd>{money(r.terms.price, r.currency)} <span className="text-muted-2 fw-normal">(recorded only)</span></dd></div>
          <div><dt>Purpose</dt><dd>{purposeLabel(catalog.data, r.terms.purpose ?? r.purpose)}</dd></div>
          <div><dt>Access</dt><dd>{r.terms.days ?? "—"} days</dd></div>
          <div><dt>Data</dt><dd>{r.subject}</dd></div>
        </dl>
        <StatusPill status={r.status} />
        {children}
      </div>
    </div>
  );
}

// --------------------------------------------------------------------- requester: Screen 3

function Negotiation({ r }: { r: AccessRequest }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [text, setText] = useState("");
  const chatRef = useRef<HTMLDivElement>(null);
  const set = (d: AccessRequest) => {
    qc.setQueryData(["request", r.id], d);
    qc.invalidateQueries({ queryKey: ["requests"] });
  };
  useEffect(() => {
    chatRef.current?.scrollTo({ top: chatRef.current.scrollHeight, behavior: "smooth" });
  }, [r.messages.length]);

  const send = useMutation({
    mutationFn: async (body: string) => (await api.post<AccessRequest>(`/requests/${r.id}/messages`, { body })).data,
    onSuccess: (d) => { set(d); setText(""); },
  });
  const once = useSingleFlight();
  const [confirmWithdraw, setConfirmWithdraw] = useState(false);
  const accept = useMutation({
    mutationFn: async () => (await api.post<AccessRequest>(`/requests/${r.id}/accept`)).data,
    onSuccess: (d) => {
      set(d);
      if (d.status === "awaiting_owner") toast("Terms accepted. The owner makes the final decision.");
      else toast("The owner's limits changed, so those terms can't be accepted. See the agent's new reply.", "info");
    },
  });
  const reopen = useMutation({
    mutationFn: async () => (await api.post<AccessRequest>(`/requests/${r.id}/reopen`)).data,
    onSuccess: (d) => { set(d); toast("Negotiation reopened. You can message the agent again.", "info"); },
  });
  const withdraw = useMutation({
    mutationFn: async () => (await api.post<AccessRequest>(`/requests/${r.id}/withdraw`)).data,
    onSuccess: (d) => { set(d); setConfirmWithdraw(false); toast("Request withdrawn", "info"); },
  });
  const open = OPEN.includes(r.status);
  const negotiating = r.status === "negotiating";

  return (
    <div className="container-xl">
      <PageHeader title={`${r.subject}, profile ${r.owner_code}`}
        subtitle={<>Requested {date(r.created_at)} · {open ? `open until ${date(r.expires_at)}` : `closed`}</>}
        actions={<Link to="/requests/outgoing" className="btn btn-light border"><i className="bi bi-arrow-left me-1" />My requests</Link>} />
      <div className="row g-4">
        <div className="col-lg-8">
          <div className="card">
            <div className="card-body">
              <div className="chat" ref={chatRef} aria-live="polite">
                {r.messages.map((m) => <Bubble key={m.id} m={m} mine="requester" />)}
                {send.isPending && <div className="bubble agent"><div className="who">Owner's AI agent</div><span className="spinner-grow spinner-grow-sm" /> typing…</div>}
              </div>
              <ErrorAlert error={send.error ?? accept.error ?? reopen.error} className="mt-3" />
              {negotiating && !send.isPending && r.terms.price !== null && (
                <div className="d-flex flex-wrap gap-2 mt-3" aria-label="Quick replies">
                  {[
                    `Could you do ${money(Math.round(r.terms.price * 0.95), r.currency)}?`,
                    ...(r.terms.days && r.terms.days > 7 ? [`${Math.round(r.terms.days / 2)} days would be enough.`] : []),
                    "Is that your best price?",
                  ].map((q) => (
                    <button key={q} type="button" className="btn btn-sm btn-light border rounded-pill" onClick={() => once(() => send.mutateAsync(q))}>
                      {q}
                    </button>
                  ))}
                </div>
              )}
              {r.status === "awaiting_owner" && (
                <div className="alert alert-info d-flex flex-wrap align-items-center gap-2 mt-3 mb-0">
                  <i className="bi bi-hourglass-split" />
                  <span className="flex-grow-1">You accepted these terms. They stay fixed while the owner decides.</span>
                  <button className="btn btn-sm btn-outline-primary" disabled={reopen.isPending} onClick={() => once(() => reopen.mutateAsync())}>
                    Reopen negotiation
                  </button>
                </div>
              )}
              {negotiating && (
                <form className="d-flex gap-2 mt-3" onSubmit={(e: FormEvent) => { e.preventDefault(); if (text.trim()) once(() => send.mutateAsync(text.trim())); }}>
                  <input className="form-control" placeholder="Write a message, e.g. “30 days at £45 works.”" value={text}
                    maxLength={2000} onChange={(e) => setText(e.target.value)} aria-label="Message" />
                  <button className="btn btn-primary px-4" disabled={send.isPending || !text.trim()}>Send</button>
                </form>
              )}
            </div>
          </div>
        </div>
        <div className="col-lg-4">
          <div className="sticky-side d-grid gap-3">
            <TermsCard r={r}>
              <div className="d-grid gap-2 mt-3">
                {r.can_accept_terms && (
                  <button className="btn btn-primary" disabled={accept.isPending} onClick={() => once(() => accept.mutateAsync())}>
                    {accept.isPending && <Spin />}Accept terms
                  </button>
                )}
                {open && (
                  <button className="btn btn-outline-secondary btn-sm" onClick={() => setConfirmWithdraw(true)}>
                    Withdraw request
                  </button>
                )}
              </div>
            </TermsCard>
            {r.status === "approved" && (
              <div className="card border-success-subtle">
                <div className="card-body">
                  <div className="section-title text-success"><i className="bi bi-unlock me-1" />Access granted</div>
                  <p className="small text-secondary">Until {date(r.access_expires_at)} ({r.access_expires_at ? daysLeft(r.access_expires_at) : 0} days left).</p>
                  <div className="d-grid gap-2">
                    {r.grants.map((g) => (
                      <Link key={g.id} to={`/granted/${g.record_id}`} className={`btn ${g.active ? "btn-success" : "btn-light border disabled"}`}>
                        <i className="bi bi-eye me-1" />{g.subject}
                      </Link>
                    ))}
                  </div>
                </div>
              </div>
            )}
            <p className="small text-muted-2 px-1">
              <i className="bi bi-info-circle me-1" />You are talking to an AI agent. The owner makes the final decision. Data is self-declared.
            </p>
          </div>
        </div>
      </div>
      <Modal show={confirmWithdraw} title="Withdraw this request?" onClose={() => setConfirmWithdraw(false)}
        footer={<>
          <button className="btn btn-light" onClick={() => setConfirmWithdraw(false)}>Keep it</button>
          <button className="btn btn-danger" disabled={withdraw.isPending} onClick={() => once(() => withdraw.mutateAsync())}>
            {withdraw.isPending && <Spin />}Withdraw
          </button>
        </>}>
        <ErrorAlert error={withdraw.error} />
        The owner's agent will stop negotiating and this can't be undone. You can send a new request later.
      </Modal>
    </div>
  );
}

// --------------------------------------------------------------------- owner: Screen 4

function OwnerReview({ r }: { r: AccessRequest }) {
  const qc = useQueryClient();
  const once = useSingleFlight();
  const toast = useToast();
  const catalog = useCatalog();
  const [declineOpen, setDeclineOpen] = useState(false);
  const [counterOpen, setCounterOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [counter, setCounter] = useState({ price: r.terms.price ?? 0, days: r.terms.days ?? r.requested_days, message: "" });
  const stop = useStopAccess();
  const activity = useQuery({
    queryKey: ["history", "request", r.id, r.status, r.messages.length],
    queryFn: async () => (await api.get<Page<Activity>>("/history", { params: { request_id: r.id, page_size: 20 } })).data,
  });
  const done = (d: AccessRequest, msg: string, tone: "success" | "info" = "success") => {
    qc.setQueryData(["request", r.id], d);
    qc.invalidateQueries({ queryKey: ["requests"] });
    qc.invalidateQueries({ queryKey: ["grants"] });
    toast(msg, tone);
  };
  const approve = useMutation({
    mutationFn: async () => (await api.post<AccessRequest>(`/requests/${r.id}/approve`)).data,
    onSuccess: (d) => done(d, `Access approved for ${d.requester_code}`),
  });
  const decline = useMutation({
    mutationFn: async () => (await api.post<AccessRequest>(`/requests/${r.id}/decline`, { reason: reason || null })).data,
    onSuccess: (d) => { setDeclineOpen(false); done(d, "Request declined", "info"); },
  });
  const sendCounter = useMutation({
    mutationFn: async () => (await api.post<AccessRequest>(`/requests/${r.id}/counter`, {
      price: counter.price, days: counter.days, message: counter.message || null })).data,
    onSuccess: (d) => { setCounterOpen(false); done(d, "Counter-offer sent"); },
  });
  const open = OPEN.includes(r.status);

  return (
    <div className="container-xl">
      <PageHeader title={open ? "Approve this request?" : r.subject}
        subtitle={<>From {r.requester_code}{r.requester_org && `, ${r.requester_org}`} · {date(r.created_at, true)}</>}
        actions={<Link to="/requests/incoming" className="btn btn-light border"><i className="bi bi-arrow-left me-1" />Requests</Link>} />
      <div className="row g-4">
        <div className="col-lg-6 d-grid gap-4 align-content-start">
          <div className="card">
            <div className="card-body">
              <dl className="kv">
                <div><dt>Requester</dt><dd>{r.requester_code}{r.requester_org && `, ${r.requester_org}`}</dd></div>
                <div><dt>Data</dt><dd>{r.subject}{r.scope !== "record" && <span className="pill pill-warning ms-2">{r.scope === "profile" ? "All records" : "Whole category"}</span>}</dd></div>
                <div><dt>Purpose</dt><dd>{purposeLabel(catalog.data, r.terms.purpose ?? r.purpose)}{r.purpose_note && <div className="small text-secondary fw-normal">“{r.purpose_note}”</div>}</dd></div>
                <div><dt>Access</dt><dd>{r.terms.days ?? r.requested_days} days</dd></div>
                <div><dt>Agreed price</dt><dd>{money(r.terms.price, r.currency)} <span className="text-muted-2 fw-normal">(recorded only)</span></dd></div>
                <div><dt>Status</dt><dd><StatusPill status={r.status} /></dd></div>
              </dl>
              {r.limit_warnings.length > 0 && (
                <div className="alert alert-warning small mt-3 mb-0">
                  <div className="fw-semibold mb-1"><i className="bi bi-exclamation-triangle me-1" />These terms don't fit your current limits</div>
                  <ul className="mb-0 ps-3">{r.limit_warnings.map((w) => <li key={w}>{w}</li>)}</ul>
                  <div className="mt-1">You can still approve, decline, or send a counter-offer.</div>
                </div>
              )}
              <ErrorAlert error={approve.error ?? decline.error} className="mt-3" />
              {open && (
                <div className="d-flex flex-wrap gap-2 mt-3">
                  <button className="btn btn-primary" disabled={approve.isPending || r.terms.price === null} onClick={() => once(() => approve.mutateAsync())}>
                    {approve.isPending && <Spin />}Approve access
                  </button>
                  <button className="btn btn-outline-primary" onClick={() => setDeclineOpen(true)}>Decline</button>
                  <button className="btn btn-link" onClick={() => setCounterOpen(true)}>Counter-offer</button>
                </div>
              )}
              {r.status === "negotiating" && <p className="small text-secondary mt-3 mb-0">The requester has not accepted these terms yet. You can still approve them as they are.</p>}
            </div>
          </div>
          <div className="card">
            <div className="card-header py-3"><strong>Negotiation</strong> <span className="text-secondary small">between your agent and {r.requester_code}</span></div>
            <div className="card-body"><div className="chat">{r.messages.map((m) => <Bubble key={m.id} m={m} mine="owner" />)}</div></div>
          </div>
        </div>
        <div className="col-lg-6 d-grid gap-4 align-content-start">
          <div>
            <h2 className="h5 mb-3">Who has access now</h2>
            <div className="card"><div className="card-body py-0">
              {r.grants.length === 0 ? <p className="text-secondary small py-3 mb-0">No access granted for this request.</p>
                : r.grants.map((g) => <GrantRow key={g.id} g={g} onStop={(x) => once(() => stop.mutateAsync(x.id).then(() => qc.invalidateQueries({ queryKey: ["request", r.id] })))} />)}
            </div></div>
          </div>
          <div>
            <h2 className="h5 mb-3">Recent activity</h2>
            <div className="card"><div className="card-body py-1">
              {activity.isLoading ? <Loading /> : <Timeline items={activity.data?.items ?? []} />}
            </div></div>
          </div>
        </div>
      </div>

      <Modal show={declineOpen} title="Decline this request?" onClose={() => setDeclineOpen(false)}
        footer={<><button className="btn btn-light" onClick={() => setDeclineOpen(false)}>Cancel</button>
          <button className="btn btn-danger" disabled={decline.isPending} onClick={() => once(() => decline.mutateAsync())}>{decline.isPending && <Spin />}Decline</button></>}>
        <label className="form-label" htmlFor="reason">Reason (optional, shown to the requester)</label>
        <textarea id="reason" className="form-control" rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Modal>
      <Modal show={counterOpen} title="Make a counter-offer" onClose={() => setCounterOpen(false)}
        footer={<><button className="btn btn-light" onClick={() => setCounterOpen(false)}>Cancel</button>
          <button className="btn btn-primary" disabled={sendCounter.isPending} onClick={() => once(() => sendCounter.mutateAsync())}>{sendCounter.isPending && <Spin />}Send offer</button></>}>
        <ErrorAlert error={sendCounter.error} />
        <div className="row g-3">
          <div className="col-6">
            <label className="form-label" htmlFor="cp">Price ({r.currency})</label>
            <input id="cp" type="number" min={0} step="0.01" className="form-control" value={counter.price}
              onChange={(e) => setCounter({ ...counter, price: Number(e.target.value) })} />
          </div>
          <div className="col-6">
            <label className="form-label" htmlFor="cd">Days of access</label>
            <input id="cd" type="number" min={1} max={365} className="form-control" value={counter.days}
              onChange={(e) => setCounter({ ...counter, days: Number(e.target.value) })} />
          </div>
          <div className="col-12">
            <label className="form-label" htmlFor="cm">Message (optional)</label>
            <input id="cm" className="form-control" maxLength={1000} value={counter.message} onChange={(e) => setCounter({ ...counter, message: e.target.value })} />
          </div>
        </div>
      </Modal>
    </div>
  );
}
