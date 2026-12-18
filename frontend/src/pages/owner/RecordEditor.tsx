import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { CategorySpec, FieldValue, FileOut, RecordOut, Summary, SummaryPreview } from "@/api/types";
import { FieldInput } from "@/components/FieldInput";
import { FileViewer } from "@/components/FileViewer";
import { useToast } from "@/components/Toast";
import { ErrorAlert, Loading, Modal, PageHeader, Spin } from "@/components/ui";
import { CATEGORY_ICON, bytes, date } from "@/lib/format";
import { useCatalog } from "@/lib/queries";
import { newIdempotencyKey, useSingleFlight } from "@/lib/useSingleFlight";

type Fields = Record<string, FieldValue>;

export default function RecordEditor() {
  const { id } = useParams();
  const catalog = useCatalog();
  const record = useQuery({
    queryKey: ["record", id],
    queryFn: async () => (await api.get<RecordOut>(`/vault/records/${id}`)).data,
    enabled: !!id,
  });
  if (catalog.isLoading || (id && record.isLoading)) return <Loading />;
  if (record.error) return <div className="container-xl py-4"><ErrorAlert error={record.error} /></div>;
  if (!catalog.data) return <div className="container-xl py-4"><ErrorAlert error={catalog.error} /></div>;
  return id && record.data ? (
    <EditRecord record={record.data} spec={catalog.data.categories.find((c) => c.key === record.data.category)!}
      countries={catalog.data.countries} />
  ) : (
    <NewRecord categories={catalog.data.categories} />
  );
}

function NewRecord({ categories }: { categories: CategorySpec[] }) {
  const once = useSingleFlight();
  const idemKey = useRef(newIdempotencyKey());
  const [category, setCategory] = useState(categories[0].key);
  const [label, setLabel] = useState("");
  const [fields, setFields] = useState<Fields>({});
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const spec = categories.find((c) => c.key === category)!;
  const create = useMutation({
    // One key per form: a double tap, laggy device or retry can never create a second record.
    mutationFn: async () =>
      (await api.post<RecordOut>("/vault/records", { category, label: label.trim(), fields },
        { headers: { "Idempotency-Key": idemKey.current } })).data,
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["records"] });
      toast("Record saved and encrypted");
      navigate(`/vault/${r.id}`, { replace: true });
    },
  });
  return (
    <div className="container-xl" style={{ maxWidth: 820 }}>
      <PageHeader title="Add a record" subtitle="It is encrypted the moment you save it." />
      <form className="card" noValidate onSubmit={(e: FormEvent) => { e.preventDefault(); once(() => create.mutateAsync()); }}>
        <div className="card-body p-4">
          <ErrorAlert error={create.error} />
          <span className="form-label d-block">Category</span>
          <div className="row g-2 mb-4">
            {categories.map((c) => (
              <div className="col-4" key={c.key}>
                <label className={`role-option text-center d-block h-100 ${category === c.key ? "checked" : ""}`}>
                  <input type="radio" className="visually-hidden" name="category" aria-label={c.label} value={c.key} checked={category === c.key}
                    onChange={() => { setCategory(c.key); setFields({}); }} />
                  <i className={`bi ${CATEGORY_ICON[c.key]} fs-4 d-block mb-1 text-primary`} />
                  <span className="fw-semibold small">{c.label}</span>
                </label>
              </div>
            ))}
          </div>
          <div className="mb-3">
            <label className="form-label" htmlFor="label">Name for this record <span className="text-danger">*</span></label>
            <input id="label" className="form-control" required maxLength={120} value={label}
              placeholder="e.g. Salary history" onChange={(e) => setLabel(e.target.value)} />
            <div className="form-text">Private. Only you see this name.</div>
          </div>
          {spec.record_fields.map((f) => (
            <FieldInput key={f.key} spec={f} value={fields[f.key]} onChange={(v) => setFields((x) => ({ ...x, [f.key]: v }))} />
          ))}
        </div>
        <div className="card-footer bg-white d-flex justify-content-between p-3">
          <Link to="/vault" className="btn btn-link">Cancel</Link>
          <button className="btn btn-primary" disabled={create.isPending}>
            {create.isPending && <Spin />}<i className="bi bi-lock me-1" />Save & encrypt
          </button>
        </div>
      </form>
    </div>
  );
}

function EditRecord({ record, spec, countries }: { record: RecordOut; spec: CategorySpec; countries: string[] }) {
  const qc = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const [label, setLabel] = useState(record.label);
  const [fields, setFields] = useState<Fields>(record.fields);
  const [viewing, setViewing] = useState<FileOut | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["record", record.id] });
    qc.invalidateQueries({ queryKey: ["records"] });
  };

  const save = useMutation({
    mutationFn: async () => (await api.patch(`/vault/records/${record.id}`, { label, fields })).data,
    onSuccess: () => { refresh(); toast("Changes saved and re-encrypted"); },
  });
  const maxMb = useCatalog().data?.max_upload_mb ?? 15;
  const upload = useMutation({
    mutationFn: async (file: File) => {
      if (file.size > maxMb * 1024 * 1024) throw new Error(`“${file.name}” is ${bytes(file.size)}. Files can be up to ${maxMb} MB.`);
      if (file.size === 0) throw new Error(`“${file.name}” is empty.`);
      const fd = new FormData();
      fd.append("file", file);
      return (await api.post(`/vault/records/${record.id}/files`, fd)).data;
    },
    onSuccess: () => { refresh(); toast("File encrypted and stored"); },
  });
  const removeFile = useMutation({
    mutationFn: async (fileId: string) => api.delete(`/vault/records/${record.id}/files/${fileId}`),
    onSuccess: () => { refresh(); toast("File deleted", "info"); },
  });
  const del = useMutation({
    mutationFn: async () => api.delete(`/vault/records/${record.id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["records"] }); toast("Record deleted", "info"); navigate("/vault"); },
  });

  return (
    <div className="container-xl">
      <PageHeader
        title={<><i className={`bi ${CATEGORY_ICON[record.category]} me-2 text-primary`} />{record.label}</>}
        subtitle={<>
          <span className="pill pill-success me-2"><i className="bi bi-lock-fill" /> Encrypted</span>
          {spec.label} · added {date(record.created_at)}
          {record.active_access > 0 && <span className="pill pill-warning ms-2"><i className="bi bi-eye" />{record.active_access} with access</span>}
        </>}
        actions={<Link to="/vault" className="btn btn-light border"><i className="bi bi-arrow-left me-1" />Vault</Link>}
      />
      <div className="row g-4">
        <div className="col-lg-7 d-grid gap-4 align-content-start">
          <form className="card" noValidate onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            <div className="card-header py-3 d-flex align-items-center gap-2">
              <i className="bi bi-shield-lock text-primary" /><strong>Private data</strong>
              <span className="text-secondary small ms-auto">Only you, and requesters you approve</span>
            </div>
            <div className="card-body">
              <ErrorAlert error={save.error} />
              <div className="mb-3">
                <label className="form-label" htmlFor="elabel">Name for this record</label>
                <input id="elabel" className="form-control" value={label} maxLength={120} onChange={(e) => setLabel(e.target.value)} />
              </div>
              {spec.record_fields.map((f) => (
                <FieldInput key={f.key} spec={f} value={fields[f.key]} idPrefix="e"
                  onChange={(v) => setFields((x) => ({ ...x, [f.key]: v }))} />
              ))}
              <button className="btn btn-primary" disabled={save.isPending}>{save.isPending && <Spin />}Save changes</button>
            </div>
          </form>

          <div className="card">
            <div className="card-header py-3 d-flex align-items-center gap-2">
              <i className="bi bi-paperclip text-primary" /><strong>Files</strong>
              <span className="text-secondary small ms-auto">PDF, PNG, JPEG, WEBP, TXT, CSV · up to {maxMb} MB · encrypted</span>
            </div>
            <div className="card-body">
              <ErrorAlert error={upload.error ?? removeFile.error} />
              {record.files.length === 0 && <p className="text-secondary small">No files yet.</p>}
              <ul className="list-group list-group-flush mb-3">
                {record.files.map((f) => (
                  <li key={f.id} className="list-group-item px-0 d-flex align-items-center gap-2">
                    <i className="bi bi-file-earmark-lock fs-5 text-primary" />
                    <div className="flex-grow-1 min-w-0">
                      <div className="text-truncate fw-medium" title={f.name}>{f.name}</div>
                      <div className="small text-muted-2">{bytes(f.size_bytes)} · {date(f.created_at)}</div>
                    </div>
                    <button type="button" className="btn btn-sm btn-light border" onClick={() => setViewing(f)}>View</button>
                    <button type="button" className="btn btn-sm btn-outline-danger" aria-label="Delete file"
                      onClick={() => removeFile.mutate(f.id)}><i className="bi bi-trash" /></button>
                  </li>
                ))}
              </ul>
              <input ref={fileInput} type="file" className="d-none" accept=".pdf,.png,.jpg,.jpeg,.webp,.txt,.csv"
                onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ""; }} />
              <button type="button" className="btn btn-outline-primary" disabled={upload.isPending} onClick={() => fileInput.current?.click()}>
                {upload.isPending ? <Spin /> : <i className="bi bi-upload me-1" />}Upload file
              </button>
            </div>
          </div>

          <div className="card border-danger-subtle">
            <div className="card-body d-flex flex-wrap gap-3 align-items-center justify-content-between">
              <div>
                <div className="fw-semibold">Delete this record</div>
                <div className="small text-secondary">Removes the data, its files, its summary and ends all access.</div>
              </div>
              <button className="btn btn-outline-danger" onClick={() => setConfirmDelete(true)}>Delete</button>
            </div>
          </div>
        </div>

        <div className="col-lg-5">
          <div className="sticky-side">
            <SummaryEditor record={record} spec={spec} countries={countries} onChange={refresh} />
          </div>
        </div>
      </div>

      <FileViewer file={viewing} path={viewing ? `/vault/records/${record.id}/files/${viewing.id}` : ""} onClose={() => setViewing(null)} />
      <Modal show={confirmDelete} title="Delete record?" onClose={() => setConfirmDelete(false)}
        footer={<>
          <button className="btn btn-light" onClick={() => setConfirmDelete(false)}>Cancel</button>
          <button className="btn btn-danger" disabled={del.isPending} onClick={() => !del.isPending && del.mutate()}>{del.isPending && <Spin />}Delete permanently</button>
        </>}>
        This cannot be undone. Anyone with access loses it immediately.
      </Modal>
    </div>
  );
}

function SummaryEditor({ record, spec, countries, onChange }: {
  record: RecordOut; spec: CategorySpec; countries: string[]; onChange: () => void;
}) {
  const s: Summary | null = record.summary;
  const toast = useToast();
  const qc = useQueryClient();
  const once = useSingleFlight();
  const titles = spec.summary_titles;
  // Titles come from a fixed list. The private record name is only used if it is on the list.
  const initialTitle = s && titles.includes(s.title) ? s.title : !s && titles.includes(record.label) ? record.label : "";
  const [title, setTitle] = useState(initialTitle);
  const [country, setCountry] = useState(s?.country ?? "UK");
  const [fields, setFields] = useState<Fields>(s?.fields ?? {});
  const [preview, setPreview] = useState<SummaryPreview | null>(null);
  const body = useMemo(() => ({ title, country, fields }), [title, country, fields]);
  const dirty = !s || s.title !== title || s.country !== country || JSON.stringify(s.fields) !== JSON.stringify(fields);
  const missing = spec.summary_fields.filter((f) => f.required && (fields[f.key] === undefined || fields[f.key] === null || fields[f.key] === ""));

  useEffect(() => {
    if (!title) { setPreview(null); return; }
    const t = window.setTimeout(async () => {
      try {
        setPreview((await api.post<SummaryPreview>(`/vault/records/${record.id}/summary/preview`, body)).data);
      } catch { /* shown on save */ }
    }, 250);
    return () => window.clearTimeout(t);
  }, [body, record.id, title]);

  // Show the new status at once from the server's answer, without waiting for a refetch.
  const setSummary = (summary: Summary) =>
    qc.setQueryData<RecordOut>(["record", record.id], (old) => (old ? { ...old, summary } : old));

  const saveAndPublish = useMutation({
    mutationFn: async (publish: boolean) => {
      let out: Summary | null = s;
      if (dirty) out = (await api.put<Summary>(`/vault/records/${record.id}/summary`, body)).data;
      if (publish) out = (await api.post<Summary>(`/vault/records/${record.id}/summary/publish`)).data;
      return { publish, out };
    },
    onSuccess: ({ publish, out }) => {
      if (out) setSummary(out);
      onChange();
      toast(publish ? "Summary published. Requesters can now find it." : "Summary saved as draft");
    },
  });
  const unpublish = useMutation({
    mutationFn: async () => (await api.post<Summary>(`/vault/records/${record.id}/summary/unpublish`)).data,
    onSuccess: (out) => { setSummary(out); onChange(); toast("Summary hidden from search", "info"); },
  });

  const status = s?.status;
  const blocked = saveAndPublish.isPending || status === "removed" || !title || missing.length > 0 || (preview ? !preview.ok : false);
  return (
    <div className="card">
      <div className="card-header py-3 d-flex align-items-center gap-2">
        <i className="bi bi-globe2 text-primary" /><strong>Public summary</strong>
        <span className="ms-auto">
          {status === "published" ? <span className="pill pill-primary">Published</span>
            : status === "removed" ? <span className="pill pill-danger">Removed by admin</span>
            : <span className="pill">{status === "draft" ? "Draft" : "Not published"}</span>}
        </span>
      </div>
      <div className="card-body">
        {status === "removed" && <div className="alert alert-danger small">An administrator removed this summary: {s?.removed_reason}</div>}
        {s && !titles.includes(s.title) && (
          <div className="alert alert-info small">Titles are now chosen from a list so that no personal details can be typed in. Choose one to publish changes.</div>
        )}
        <ErrorAlert error={saveAndPublish.error ?? unpublish.error} />
        <div className="mb-3">
          <label className="form-label" htmlFor="stitle">Title <span className="text-danger">*</span></label>
          <select id="stitle" className="form-select" value={title} onChange={(e) => setTitle(e.target.value)}>
            <option value="">Choose what this data is…</option>
            {titles.map((t) => <option key={t}>{t}</option>)}
          </select>
          <div className="form-text">Chosen from a list, so your name, contact details and exact amounts can never appear.</div>
        </div>
        <div className="mb-3">
          <label className="form-label" htmlFor="scountry">Country</label>
          <select id="scountry" className="form-select" value={country} onChange={(e) => setCountry(e.target.value)}>
            {countries.map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
        <div className="row">
          {spec.summary_fields.map((f) => (
            <div className="col-sm-6 col-lg-12 col-xl-6" key={f.key}>
              <FieldInput spec={f} value={fields[f.key]} idPrefix="s" onChange={(v) => setFields((x) => ({ ...x, [f.key]: v }))} />
            </div>
          ))}
        </div>

        <div className="rounded-3 p-3 mb-3" style={{ background: "#f1f4fb" }}>
          <div className="small-caps mb-1">Preview: what requesters see</div>
          <div className="fw-semibold">{title ? (preview?.text ?? s?.text ?? "…") : "Choose a title to see the preview"}</div>
          <div className="small text-muted-2">Profile code only · Self-declared</div>
          {missing.length > 0 && <div className="small text-secondary mt-2">Still to choose: {missing.map((f) => f.label.toLowerCase()).join(", ")}.</div>}
          {preview && !preview.ok && (
            <ul className="text-danger small mt-2 mb-0 ps-3">{preview.problems.map((p) => <li key={p}>{p}</li>)}</ul>
          )}
        </div>

        <div className="d-flex flex-wrap gap-2">
          <button className="btn btn-primary" disabled={blocked || (status === "published" && !dirty)}
            onClick={() => once(() => saveAndPublish.mutateAsync(true))}>
            {saveAndPublish.isPending && <Spin />}
            {status === "published" ? "Publish changes" : "Approve & publish"}
          </button>
          {dirty && status !== "published" && (
            <button className="btn btn-light border" disabled={blocked}
              onClick={() => once(() => saveAndPublish.mutateAsync(false))}>Save draft</button>
          )}
          {status === "published" && (
            <button className="btn btn-outline-secondary" disabled={unpublish.isPending} onClick={() => once(() => unpublish.mutateAsync())}>Unpublish</button>
          )}
        </div>
      </div>
    </div>
  );
}
