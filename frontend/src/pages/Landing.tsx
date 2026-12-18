import { Link, Navigate } from "react-router-dom";
import { homeFor, useAuth } from "@/auth/AuthContext";

const STEPS = [
  ["Create", "Add records under professional, financial and education. Each record is encrypted with its own key."],
  ["Describe", "Approve a short public summary. It never shows the data itself, your name or exact amounts."],
  ["Search", "Requesters search summaries and see only a profile code like P-4821."],
  ["Negotiate", "Your AI agent discusses price, purpose and duration, always inside the limits you set."],
  ["Approve", "Nothing opens until you approve the final terms. One record never opens another."],
  ["Access & history", "Access ends on the expiry date or the moment you stop it. You see every view."],
];

const FEATURES = [
  ["bi-shield-lock", "Encrypted by default", "AES-256-GCM with a separate key per record, locked by a master key kept apart from the data."],
  ["bi-incognito", "Pseudonymous search", "Requesters find you by what your data is, never by who you are."],
  ["bi-robot", "An agent on your side", "It negotiates for you, but program code checks every term against your limits."],
  ["bi-hand-index-thumb", "You decide", "Approve, decline or stop access at any time. Requesters never receive a key."],
];

export default function Landing() {
  const { user, ready } = useAuth();
  if (ready && user) return <Navigate to={homeFor(user)} replace />;
  return (
    <>
      <section className="hero">
        <div className="container-xl">
          <div className="row align-items-center g-5">
            <div className="col-lg-7">
              <span className="pill pill-primary mb-3">
                <i className="bi bi-stars" /> Phase 1 · Your data, your terms
              </span>
              <h1 className="mb-3">
                Store your data encrypted.
                <br />
                <span className="text-primary">Share it only when you agree.</span>
              </h1>
              <p className="lead mb-4">
                Publish a safe summary, let others find it, and let your AI agent negotiate. The full data opens only
                after you approve, only for that requester, and only until the date you choose.
              </p>
              <div className="d-flex flex-wrap gap-2">
                <Link to="/register" className="btn btn-primary btn-lg px-4">
                  Create your vault
                </Link>
                <Link to="/register?role=requester" className="btn btn-outline-primary btn-lg px-4">
                  I want to request data
                </Link>
              </div>
            </div>
            <div className="col-lg-5">
              <div className="card border-0 shadow-lg">
                <div className="card-body p-4">
                  <div className="small-caps mb-2">What others see</div>
                  <div className="fw-semibold fs-5">Salary history, 5 years, software industry, UK</div>
                  <div className="text-muted-2 small mb-3">Profile P-4821 · Self-declared</div>
                  <div className="d-flex gap-2 mb-4">
                    <span className="pill pill-success">
                      <i className="bi bi-lock-fill" /> Encrypted
                    </span>
                    <span className="pill">Your name hidden</span>
                  </div>
                  <div className="small-caps mb-2">Your limits</div>
                  <dl className="kv small">
                    <div>
                      <dt>Minimum price</dt>
                      <dd>£40</dd>
                    </div>
                    <div>
                      <dt>Purposes</dt>
                      <dd>Research, hiring</dd>
                    </div>
                    <div>
                      <dt>Longest access</dt>
                      <dd>30 days</dd>
                    </div>
                  </dl>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="container-xl py-5">
        <h2 className="h3 mb-4">How it works</h2>
        <div className="row g-3">
          {STEPS.map(([t, d], i) => (
            <div className="col-sm-6 col-lg-4" key={t}>
              <div className="card step-card card-hover">
                <div className="card-body">
                  <span className="step-num mb-3">{i + 1}</span>
                  <h3 className="h6 mb-1">{t}</h3>
                  <p className="text-secondary small mb-0">{d}</p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="container-xl pb-5">
        <div className="row g-4">
          {FEATURES.map(([icon, t, d]) => (
            <div className="col-md-6 col-lg-3" key={t}>
              <span className="feature-icon mb-3">
                <i className={`bi ${icon}`} />
              </span>
              <h3 className="h6">{t}</h3>
              <p className="text-secondary small mb-0">{d}</p>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
