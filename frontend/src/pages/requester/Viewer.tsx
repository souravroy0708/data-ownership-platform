import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { FileOut, RecordView } from "@/api/types";
import { FileViewer } from "@/components/FileViewer";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { bytes, cap, date, daysLeft } from "@/lib/format";
import { useCatalog } from "@/lib/queries";

export default function Viewer() {
  const { recordId } = useParams();
  const catalog = useCatalog();
  const [file, setFile] = useState<FileOut | null>(null);
  const q = useQuery({
    queryKey: ["view", recordId],
    queryFn: async () => (await api.get<RecordView>(`/access/records/${recordId}`)).data,
    staleTime: 0,
    gcTime: 0, // never keep decrypted data in the cache after leaving
  });
  if (q.isLoading) return <Loading label="Checking access and decrypting…" />;
  if (q.error || !q.data)
    return (
      <div className="container-xl py-5" style={{ maxWidth: 720 }}>
        <ErrorAlert error={q.error} />
        <Link to="/granted" className="btn btn-light border">Back to granted data</Link>
      </div>
    );
  const v = q.data;
  // Watermark in the viewer's own time zone (the server sends the exact time).
  const when = v.viewed_at ? new Date(v.viewed_at).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short" }) : "";
  const watermark = v.viewer_code ? `Viewed by ${v.viewer_code} · ${when} · self-declared` : v.watermark;
  const spec = catalog.data?.categories.find((c) => c.key === v.category);
  const labelFor = (k: string) => spec?.record_fields.find((f) => f.key === k)?.label ?? cap(k);

  return (
    <div className="container-xl" style={{ maxWidth: 960 }}>
      <PageHeader title={v.label} subtitle={<>Profile {v.owner_code} · {cap(v.category)} · access until {date(v.expires_at)} ({daysLeft(v.expires_at)} days left)</>}
        actions={<Link to="/granted" className="btn btn-light border"><i className="bi bi-arrow-left me-1" />Granted data</Link>} />
      <div className="alert alert-warning d-flex gap-2 small">
        <i className="bi bi-exclamation-triangle mt-1" />
        <div>Self-declared by the owner and not verified. Use only for the agreed purpose and period. Every view is recorded in the owner's history.</div>
      </div>
      <div className="card watermarked no-select" data-watermark={`${watermark}   `.repeat(8)} onContextMenu={(e) => e.preventDefault()}>
        <div className="card-body p-4">
          <dl className="kv">
            {Object.entries(v.fields).map(([k, val]) => (
              <div key={k}><dt>{labelFor(k)}</dt><dd style={{ whiteSpace: "pre-wrap" }}>{String(val ?? "—")}</dd></div>
            ))}
          </dl>
          {v.files.length > 0 && (
            <>
              <div className="section-title mt-4">Files</div>
              <div className="d-grid gap-2">
                {v.files.map((f) => (
                  <button key={f.id} className="btn btn-light border text-start d-flex align-items-center gap-2" onClick={() => setFile(f)}>
                    <i className="bi bi-file-earmark-lock text-primary fs-5" />
                    <span className="flex-grow-1 text-truncate">{f.name}</span>
                    <span className="small text-muted-2">{bytes(f.size_bytes)}</span>
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
      <p className="small text-muted-2 mt-2">{watermark}</p>
      <FileViewer file={file} path={file ? `/access/records/${v.record_id}/files/${file.id}` : ""} watermark={watermark} onClose={() => setFile(null)} />
    </div>
  );
}
