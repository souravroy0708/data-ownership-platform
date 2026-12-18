import { useEffect, type ReactNode } from "react";
import { errorMessage } from "@/api/client";
import type { RequestStatus } from "@/api/types";

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="page-header d-flex flex-wrap gap-3 align-items-end justify-content-between">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="d-flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="d-flex align-items-center justify-content-center gap-2 py-5 text-secondary" role="status">
      <span className="spinner-border spinner-border-sm" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorAlert({ error, className = "" }: { error: unknown; className?: string }) {
  if (!error) return null;
  return (
    <div className={`alert alert-danger d-flex gap-2 align-items-start ${className}`} role="alert">
      <i className="bi bi-exclamation-circle mt-1" />
      <div>{errorMessage(error)}</div>
    </div>
  );
}

export function Empty({ icon, title, children }: { icon: string; title: string; children?: ReactNode }) {
  return (
    <div className="empty-state">
      <i className={`bi ${icon}`} />
      <h2 className="h6 mt-3 mb-1 text-body">{title}</h2>
      {children && <div className="small">{children}</div>}
    </div>
  );
}

const STATUS: Record<RequestStatus, { label: string; tone: string; icon: string }> = {
  negotiating: { label: "Negotiating", tone: "pill-info", icon: "bi-chat-dots" },
  awaiting_owner: { label: "Waiting for owner approval", tone: "pill-warning", icon: "bi-hourglass-split" },
  approved: { label: "Approved", tone: "pill-success", icon: "bi-check2-circle" },
  declined: { label: "Declined", tone: "pill-danger", icon: "bi-x-circle" },
  expired: { label: "Expired", tone: "", icon: "bi-clock-history" },
  withdrawn: { label: "Withdrawn", tone: "", icon: "bi-arrow-counterclockwise" },
  revoked: { label: "Access stopped", tone: "pill-danger", icon: "bi-slash-circle" },
};

export function StatusPill({ status, short = false }: { status: RequestStatus; short?: boolean }) {
  const s = STATUS[status];
  const label = short && status === "awaiting_owner" ? "Needs approval" : s.label;
  return (
    <span className={`pill ${s.tone}`}>
      <i className={`bi ${s.icon}`} />
      {label}
    </span>
  );
}

export function Modal({
  show,
  title,
  onClose,
  children,
  footer,
  size,
}: {
  show: boolean;
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  size?: "sm" | "lg" | "xl";
}) {
  useEffect(() => {
    if (!show) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [show, onClose]);
  if (!show) return null;
  return (
    <div className="modal modal-backdrop-custom" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal-dialog w-100 ${size ? `modal-${size}` : ""} my-4`} role="dialog" aria-modal="true">
        <div className="modal-content shadow-lg border-0">
          <div className="modal-header">
            <h2 className="modal-title h5">{title}</h2>
            <button type="button" className="btn-close" aria-label="Close" onClick={onClose} />
          </div>
          <div className="modal-body">{children}</div>
          {footer && <div className="modal-footer">{footer}</div>}
        </div>
      </div>
    </div>
  );
}

export function Spin() {
  return <span className="spinner-border spinner-border-sm me-2" aria-hidden="true" />;
}

/** Placeholder cards while data loads: the layout doesn't jump when content arrives. */
export function SkeletonList({ rows = 3 }: { rows?: number }) {
  return (
    <div className="d-grid gap-2" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="card">
          <div className="card-body d-flex gap-3 align-items-center">
            <span className="skeleton rounded-3" style={{ width: 42, height: 42 }} />
            <div className="flex-grow-1">
              <span className="skeleton d-block mb-2" style={{ width: "45%", height: 14 }} />
              <span className="skeleton d-block" style={{ width: "70%", height: 11 }} />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

/** How much of an access period is left, as a thin bar. */
export function ExpiryBar({ start, end }: { start: string; end: string }) {
  const s = new Date(start).getTime();
  const e = new Date(end).getTime();
  const left = Math.max(0, Math.min(1, (e - Date.now()) / Math.max(1, e - s)));
  const tone = left < 0.15 ? "bg-danger" : left < 0.4 ? "bg-warning" : "bg-success";
  return (
    <div className="progress mt-2" style={{ height: 4 }} role="progressbar" aria-label="Access time left"
      aria-valuenow={Math.round(left * 100)} aria-valuemin={0} aria-valuemax={100}>
      <div className={`progress-bar ${tone}`} style={{ width: `${left * 100}%` }} />
    </div>
  );
}

/** Highlights the words of a search query inside a text. */
export function Highlight({ text, query }: { text: string; query?: string }) {
  const words = (query ?? "").toLowerCase().split(/\s+/).filter((w) => w.length > 1);
  if (!words.length) return <>{text}</>;
  const re = new RegExp(`(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
  return <>{text.split(re).map((part, i) => (i % 2 ? <mark key={i} className="hl">{part}</mark> : part))}</>;
}
