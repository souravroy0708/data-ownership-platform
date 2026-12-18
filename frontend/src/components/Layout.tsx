import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { AccessRequest } from "@/api/types";
import { useAuth } from "@/auth/AuthContext";
import { useToast } from "./Toast";
import logo from "@/lib/logo.svg";

function Item({ to, icon, children, badge }: { to: string; icon: string; children: string; badge?: number }) {
  return (
    <li className="nav-item">
      <NavLink to={to} className="nav-link d-flex align-items-center gap-2">
        <i className={`bi ${icon}`} />
        {children}
        {!!badge && <span className="badge rounded-pill text-bg-warning ms-1">{badge}</span>}
      </NavLink>
    </li>
  );
}

export default function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    setOpen(false);
    setMenu(false);
  }, [location.pathname]);

  useEffect(() => {
    const close = (e: MouseEvent) => menuRef.current && !menuRef.current.contains(e.target as Node) && setMenu(false);
    const esc = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setMenu(false);
      setOpen((wasOpen) => {
        if (wasOpen) toggleRef.current?.focus(); // return focus to the menu button
        return false;
      });
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, []);

  const pending = useQuery({
    queryKey: ["requests", "incoming", "awaiting"],
    queryFn: async () =>
      (await api.get<AccessRequest[]>("/requests/incoming", { params: { status: "awaiting_owner" } })).data,
    enabled: !!user?.is_owner,
    refetchInterval: 30_000,
  });

  // Tell the owner when a new request needs approval while they're using the app.
  const toast = useToast();
  const lastCount = useRef<number | null>(null);
  useEffect(() => {
    const n = pending.data?.length;
    if (n === undefined) return;
    if (lastCount.current !== null && n > lastCount.current) toast("A new request is waiting for your approval", "info");
    lastCount.current = n;
  }, [pending.data, toast]);

  return (
    <div className="app-shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <nav className="navbar navbar-expand-lg app-navbar sticky-top">
        <div className="container-xl">
          <Link to={user ? "/" : "/"} className="navbar-brand d-flex align-items-center gap-2">
            <img src={logo} alt="" />
            <span>Data Platform</span>
          </Link>
          {user && (
            <button
              ref={toggleRef}
              className="navbar-toggler border-0"
              type="button"
              aria-label="Toggle navigation"
              aria-expanded={open}
              onClick={() => setOpen((o) => !o)}
            >
              <i className={`bi ${open ? "bi-x-lg" : "bi-list"} fs-3`} />
            </button>
          )}
          {user ? (
            <div className={`collapse navbar-collapse ${open ? "show" : ""}`}>
              <ul className="navbar-nav me-auto ms-lg-4 gap-lg-1 mt-2 mt-lg-0">
                {user.is_owner && (
                  <>
                    <li className="nav-section d-lg-none">Owner</li>
                    <Item to="/vault" icon="bi-safe2">
                      My vault
                    </Item>
                    <Item to="/requests/incoming" icon="bi-inbox" badge={pending.data?.length}>
                      Requests
                    </Item>
                    <Item to="/access" icon="bi-shield-check">
                      Access
                    </Item>
                    <Item to="/history" icon="bi-clock-history">
                      History
                    </Item>
                  </>
                )}
                {user.is_requester && (
                  <>
                    <li className="nav-section d-lg-none">Requester</li>
                    {user.is_owner && <li className="vr mx-2 d-none d-lg-block my-2" />}
                    <Item to="/search" icon="bi-search">
                      Search
                    </Item>
                    <Item to="/requests/outgoing" icon="bi-send">
                      My requests
                    </Item>
                    <Item to="/granted" icon="bi-unlock">
                      Granted data
                    </Item>
                  </>
                )}
                {user.is_admin && (
                  <>
                    <li className="nav-section d-lg-none">Admin</li>
                    <Item to="/admin" icon="bi-speedometer2">
                      Admin
                    </Item>
                  </>
                )}
              </ul>
              <div className="dropdown py-2 py-lg-0" ref={menuRef}>
                <button
                  className="btn btn-light border d-flex align-items-center gap-2"
                  onClick={() => setMenu((m) => !m)}
                  aria-expanded={menu}
                >
                  <span
                    className="rounded-circle bg-primary text-white d-inline-flex align-items-center justify-content-center fw-bold"
                    style={{ width: 26, height: 26, fontSize: 12 }}
                  >
                    {user.display_name.charAt(0).toUpperCase()}
                  </span>
                  <span className="d-lg-none d-xl-inline text-truncate" style={{ maxWidth: 140 }}>
                    {user.display_name}
                  </span>
                  <i className="bi bi-chevron-down small" />
                </button>
                <ul className={`dropdown-menu dropdown-menu-end shadow-sm ${menu ? "show" : ""}`} style={{ right: 0 }}>
                  <li className="px-3 py-2 small">
                    <div className="fw-semibold text-truncate">{user.email}</div>
                    <div className="text-muted-2">
                      {[user.is_owner && user.owner_code, user.is_requester && user.requester_code]
                        .filter(Boolean)
                        .join(" · ")}
                    </div>
                  </li>
                  <li>
                    <hr className="dropdown-divider" />
                  </li>
                  <li>
                    <Link className="dropdown-item" to="/profile">
                      <i className="bi bi-person-gear me-2" />
                      Profile & roles
                    </Link>
                  </li>
                  {user.is_owner && (
                    <li>
                      <Link className="dropdown-item" to="/limits">
                        <i className="bi bi-sliders me-2" />
                        Agent limits
                      </Link>
                    </li>
                  )}
                  <li>
                    <button
                      className="dropdown-item text-danger"
                      onClick={async () => {
                        await logout();
                        navigate("/");
                      }}
                    >
                      <i className="bi bi-box-arrow-right me-2" />
                      Sign out
                    </button>
                  </li>
                </ul>
              </div>
            </div>
          ) : (
            <div className="d-flex gap-2">
              <Link to="/login" className="btn btn-link text-decoration-none">
                Sign in
              </Link>
              <Link to="/register" className="btn btn-primary">
                Get started
              </Link>
            </div>
          )}
        </div>
      </nav>
      <main id="main" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="footer py-3 mt-5">
        <div className="container-xl d-flex flex-wrap justify-content-between gap-2">
          <span>© {new Date().getFullYear()} Data Ownership Platform · Phase 1 · test data only</span>
          <span>
            <i className="bi bi-lock me-1" />
            AES-256-GCM, one key per record
          </span>
        </div>
      </footer>
    </div>
  );
}
