import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { homeFor, useAuth } from "@/auth/AuthContext";
import { ErrorAlert, Spin } from "@/components/ui";
import logo from "@/lib/logo.svg";

function AuthShell({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <div className="auth-wrap">
      <div className="container">
        <div className="auth-card">
          <div className="text-center mb-4">
            <img src={logo} width={44} height={44} alt="" className="mb-3" />
            <h1 className="h3 mb-1">{title}</h1>
            <p className="text-secondary mb-0">{subtitle}</p>
          </div>
          <div className="card border-0 shadow-sm">
            <div className="card-body p-4">{children}</div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { login, user, ready } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const from = (location.state as { from?: string } | null)?.from;

  if (ready && user) return <Navigate to={from ?? homeFor(user)} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await login(email, password);
      navigate(from ?? homeFor(u), { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Welcome back" subtitle="Sign in to your vault or your requests">
      <ErrorAlert error={error} />
      <form onSubmit={submit} noValidate>
        <div className="mb-3">
          <label className="form-label" htmlFor="email">
            Email
          </label>
          <input
            id="email"
            type="email"
            className="form-control form-control-lg"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div className="mb-4">
          <label className="form-label" htmlFor="password">
            Password
          </label>
          <input
            id="password"
            type="password"
            className="form-control form-control-lg"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <button className="btn btn-primary btn-lg w-100" disabled={busy || !email || !password}>
          {busy && <Spin />}Sign in
        </button>
      </form>
      <p className="text-center text-secondary small mt-4 mb-0">
        New here? <Link to="/register">Create an account</Link>
      </p>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register, user, ready } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [form, setForm] = useState({
    display_name: "",
    email: "",
    password: "",
    organisation: "",
    as_owner: params.get("role") !== "requester",
    as_requester: params.get("role") === "requester",
  });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  if (ready && user) return <Navigate to={homeFor(user)} replace />;
  const set = (k: keyof typeof form, v: string | boolean) => setForm((f) => ({ ...f, [k]: v }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await register({ ...form, organisation: form.organisation || null });
      navigate(homeFor(u), { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const roles: [keyof typeof form, string, string, string][] = [
    ["as_owner", "bi-safe2", "Data owner", "Store records and decide who sees them"],
    ["as_requester", "bi-search", "Requester", "Search summaries and request access"],
  ];

  return (
    <AuthShell title="Create your account" subtitle="One account can be both an owner and a requester">
      <ErrorAlert error={error} />
      <form onSubmit={submit}>
        <div className="mb-3">
          <label className="form-label" htmlFor="name">
            Your name
          </label>
          <input id="name" className="form-control" required minLength={2} value={form.display_name}
            onChange={(e) => set("display_name", e.target.value)} autoComplete="name" />
          <div className="form-text">Never shown to requesters.</div>
        </div>
        <div className="mb-3">
          <label className="form-label" htmlFor="remail">
            Email
          </label>
          <input id="remail" type="email" className="form-control" required value={form.email}
            onChange={(e) => set("email", e.target.value)} autoComplete="email" />
        </div>
        <div className="mb-3">
          <label className="form-label" htmlFor="rpass">
            Password
          </label>
          <input id="rpass" type="password" className="form-control" required minLength={10} value={form.password}
            onChange={(e) => set("password", e.target.value)} autoComplete="new-password" />
          <div className="form-text">At least 10 characters.</div>
        </div>
        <div className="mb-3">
          <span className="form-label d-block">I want to</span>
          <div className="d-grid gap-2">
            {roles.map(([key, icon, title, desc]) => (
              <label key={key} className={`role-option d-flex gap-3 align-items-start ${form[key] ? "checked" : ""}`}>
                <input type="checkbox" className="form-check-input mt-1" checked={form[key] as boolean}
                  onChange={(e) => set(key, e.target.checked)} />
                <div>
                  <div className="fw-semibold"><i className={`bi ${icon} me-2`} />{title}</div>
                  <div className="small text-secondary">{desc}</div>
                </div>
              </label>
            ))}
          </div>
        </div>
        {form.as_requester && (
          <div className="mb-3">
            <label className="form-label" htmlFor="org">
              Organisation type <span className="text-secondary fw-normal">(shown to owners)</span>
            </label>
            <input id="org" className="form-control" placeholder="e.g. research company, employer, lender"
              value={form.organisation} onChange={(e) => set("organisation", e.target.value)} />
          </div>
        )}
        <button className="btn btn-primary btn-lg w-100 mt-2" disabled={busy || !(form.as_owner || form.as_requester)}>
          {busy && <Spin />}Create account
        </button>
      </form>
      <p className="text-center text-secondary small mt-4 mb-0">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </AuthShell>
  );
}
