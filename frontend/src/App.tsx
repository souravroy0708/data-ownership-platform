import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Guard from "./components/Guard";
import { Loading } from "./components/ui";
import Landing from "./pages/Landing";
import { LoginPage, RegisterPage } from "./pages/Auth";

// Route-level code splitting keeps the first load small.
const Vault = lazy(() => import("./pages/owner/Vault"));
const RecordEditor = lazy(() => import("./pages/owner/RecordEditor"));
const LimitsPage = lazy(() => import("./pages/owner/LimitsPage"));
const Incoming = lazy(() => import("./pages/owner/Incoming"));
const AccessPage = lazy(() => import("./pages/owner/AccessPage"));
const History = lazy(() => import("./pages/owner/History"));
const Search = lazy(() => import("./pages/requester/Search"));
const Outgoing = lazy(() => import("./pages/requester/Outgoing"));
const Granted = lazy(() => import("./pages/requester/Granted"));
const Viewer = lazy(() => import("./pages/requester/Viewer"));
const RequestDetail = lazy(() => import("./pages/RequestDetail"));
const Admin = lazy(() => import("./pages/admin/Admin"));
const Profile = lazy(() => import("./pages/Profile"));
const NotFound = lazy(() => import("./pages/NotFound"));

export default function App() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Landing />} />
          <Route path="login" element={<LoginPage />} />
          <Route path="register" element={<RegisterPage />} />

          <Route path="vault" element={<Guard role="owner"><Vault /></Guard>} />
          <Route path="vault/new" element={<Guard role="owner"><RecordEditor /></Guard>} />
          <Route path="vault/:id" element={<Guard role="owner"><RecordEditor /></Guard>} />
          <Route path="limits" element={<Guard role="owner"><LimitsPage /></Guard>} />
          <Route path="requests/incoming" element={<Guard role="owner"><Incoming /></Guard>} />
          <Route path="access" element={<Guard role="owner"><AccessPage /></Guard>} />
          <Route path="history" element={<Guard role="owner"><History /></Guard>} />

          <Route path="search" element={<Guard role="requester"><Search /></Guard>} />
          <Route path="requests/outgoing" element={<Guard role="requester"><Outgoing /></Guard>} />
          <Route path="granted" element={<Guard role="requester"><Granted /></Guard>} />
          <Route path="granted/:recordId" element={<Guard role="requester"><Viewer /></Guard>} />

          <Route path="requests/:id" element={<Guard><RequestDetail /></Guard>} />
          <Route path="profile" element={<Guard><Profile /></Guard>} />
          <Route path="admin" element={<Guard role="admin"><Admin /></Guard>} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
