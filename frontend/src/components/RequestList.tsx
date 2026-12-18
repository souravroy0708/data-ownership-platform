import { Link } from "react-router-dom";
import type { AccessRequest } from "@/api/types";
import { money, relative } from "@/lib/format";
import { purposeLabel, useCatalog } from "@/lib/queries";
import { StatusPill } from "./ui";

export function RequestList({ items, viewer }: { items: AccessRequest[]; viewer: "owner" | "requester" }) {
  const catalog = useCatalog();
  return (
    <div className="d-grid gap-2">
      {items.map((r) => {
        const t = r.terms;
        return (
          <Link key={r.id} to={`/requests/${r.id}`} className="card card-hover text-reset">
            <div className="card-body py-3 d-flex flex-wrap gap-3 align-items-center">
              <div className="flex-grow-1" style={{ minWidth: 200 }}>
                <div className="fw-semibold">
                  {r.subject}
                  <span className="text-muted-2 fw-normal">
                    {" "}· {viewer === "owner" ? `${r.requester_code}${r.requester_org ? `, ${r.requester_org}` : ""}` : `profile ${r.owner_code}`}
                  </span>
                </div>
                <div className="small text-muted-2">
                  {purposeLabel(catalog.data, t.purpose ?? r.purpose)} · {t.days ?? r.requested_days} days ·{" "}
                  {money(t.price ?? r.offered_price, r.currency)} · updated {relative(r.updated_at)}
                </div>
              </div>
              <StatusPill status={r.status} short />
              <i className="bi bi-chevron-right text-muted-2 d-none d-sm-inline" />
            </div>
          </Link>
        );
      })}
    </div>
  );
}

export const OPEN = ["negotiating", "awaiting_owner"];
