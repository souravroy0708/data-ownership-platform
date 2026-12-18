import { useEffect, useState } from "react";
import { errorMessage, fetchBlobUrl } from "@/api/client";
import type { FileOut } from "@/api/types";
import { bytes } from "@/lib/format";
import { Loading, Modal } from "./ui";

/** Shows a decrypted file on screen. Files are fetched with the bearer token and shown from memory. */
export function FileViewer({ path, file, watermark, onClose }: {
  path: string;
  file: FileOut | null;
  watermark?: string;
  onClose: () => void;
}) {
  const [state, setState] = useState<{ url?: string; text?: string; error?: string }>({});

  useEffect(() => {
    if (!file) return;
    let url: string | undefined;
    let cancelled = false;
    setState({});
    fetchBlobUrl(path)
      .then(async (r) => {
        url = r.url;
        if (cancelled) return;
        if (file.content_type.startsWith("text/")) {
          const text = await (await fetch(r.url)).text();
          setState({ text });
        } else setState({ url: r.url });
      })
      .catch((e) => !cancelled && setState({ error: errorMessage(e) }));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [path, file]);

  if (!file) return null;
  return (
    <Modal show title={<><i className="bi bi-file-earmark-lock me-2" />{file.name}</>} onClose={onClose} size="xl">
      <div className="small text-secondary mb-2">
        {file.content_type} · {bytes(file.size_bytes)}
      </div>
      <div className={watermark ? "watermarked no-select border rounded" : "border rounded"}
        data-watermark={watermark ? `${watermark}   `.repeat(6) : undefined}
        onContextMenu={watermark ? (e) => e.preventDefault() : undefined}>
        {state.error && <div className="alert alert-danger m-3">{state.error}</div>}
        {!state.error && !state.url && state.text === undefined && <Loading label="Decrypting…" />}
        {state.text !== undefined && <pre className="p-3 mb-0" style={{ whiteSpace: "pre-wrap" }}>{state.text}</pre>}
        {state.url && file.content_type.startsWith("image/") && (
          <img src={state.url} alt={file.name} className="img-fluid d-block mx-auto" />
        )}
        {state.url && file.content_type === "application/pdf" && (
          <iframe title={file.name} src={`${state.url}#toolbar=0`} className="w-100" style={{ height: "70vh", border: 0 }} />
        )}
      </div>
    </Modal>
  );
}
