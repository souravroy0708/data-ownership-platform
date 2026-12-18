import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "@/auth/AuthContext";
import { Loading } from "./ui";

type Role = "owner" | "requester" | "admin";

export default function Guard({ role, children }: { role?: Role; children: ReactNode }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) return <Loading />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  const allowed =
    !role ||
    (role === "owner" && user.is_owner) ||
    (role === "requester" && user.is_requester) ||
    (role === "admin" && user.is_admin);
  if (!allowed) {
    return (
      <div className="container-xl py-5">
        <div className="alert alert-warning">
          This page needs the <strong>{role}</strong> role.{" "}
          {role !== "admin" && (
            <>
              Turn it on in <a href="/profile">Profile & roles</a>.
            </>
          )}
        </div>
      </div>
    );
  }
  return <>{children}</>;
}
