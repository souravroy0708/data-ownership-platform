import type { FieldSpec, FieldValue } from "@/api/types";

export function FieldInput({ spec, value, onChange, idPrefix = "f" }: {
  spec: FieldSpec;
  value: FieldValue | undefined;
  onChange: (v: FieldValue) => void;
  idPrefix?: string;
}) {
  const id = `${idPrefix}-${spec.key}`;
  const v = value ?? "";
  return (
    <div className="mb-3">
      <label className="form-label" htmlFor={id}>
        {spec.label}
        {spec.required && <span className="text-danger ms-1">*</span>}
      </label>
      {spec.type === "textarea" ? (
        <textarea id={id} className="form-control" rows={4} required={spec.required} value={v}
          onChange={(e) => onChange(e.target.value)} />
      ) : spec.type === "select" ? (
        <select id={id} className="form-select" required={spec.required} value={v}
          onChange={(e) => onChange(e.target.value || null)}>
          <option value="">Choose…</option>
          {spec.options?.map((o) => (
            <option key={o} value={o}>{o}</option>
          ))}
        </select>
      ) : (
        <input id={id} className="form-control" type={spec.type === "number" ? "number" : "text"}
          inputMode={spec.type === "number" ? "decimal" : undefined} required={spec.required} value={v}
          min={spec.min} max={spec.max} maxLength={spec.type === "text" ? 5000 : undefined}
          onChange={(e) => onChange(spec.type === "number" ? (e.target.value === "" ? null : Number(e.target.value)) : e.target.value)} />
      )}
    </div>
  );
}
