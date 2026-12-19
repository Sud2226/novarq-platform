import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode, useEffect, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { Navigate, Outlet, RouterProvider, createBrowserRouter } from "react-router-dom";
import { AppLayout } from "./components/Layout";
import { Spinner, ToastProvider } from "./components/ui";
import "./index.css";
import { ON_PLATFORM } from "./lib/api";
import { AuthProvider, useAuth } from "./lib/auth";
import { setCurrency } from "./lib/format";
import { AIPage, AdminPage, ModellingPage, SettingsPage } from "./pages/Admin";
import { LoginPage, RegisterPage } from "./pages/Auth";
import DashboardBuilder from "./pages/DashboardBuilder";
import DashboardsPage, { ReportsPage } from "./pages/Dashboards";
import { AutomationPage, DataSourcesPage, MarketplacePage, WorkspacePage } from "./pages/Data";
import DatasetDetail from "./pages/DatasetDetail";
import OverviewPage from "./pages/Overview";

const qc = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } } });

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  useEffect(() => {
    if (user) setCurrency(user.organization.currency);
  }, [user]);
  if (loading) return <Spinner label="Starting NOVARQ INSIGHT…" />;
  if (!user && ON_PLATFORM)
    return (
      <div className="mx-auto mt-24 max-w-md px-6 text-center text-sm text-slate-600">
        <p>NOVARQ INSIGHT couldn’t open your account. Try again in a moment, or ask an administrator to check your access.</p>
        <a href="/" className="mt-4 inline-block font-medium text-brand-600 hover:underline">Back to all applications</a>
      </div>
    );
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <Spinner />;
  return user ? <Navigate to="/" replace /> : <>{children}</>;
}

function Root() {
  return (
    <AuthProvider>
      <ToastProvider>
        <Outlet />
      </ToastProvider>
    </AuthProvider>
  );
}

const router = createBrowserRouter([
  {
    element: <Root />,
    children: [
      { path: "/login", element: ON_PLATFORM ? <Navigate to="/" replace /> : <PublicOnly><LoginPage /></PublicOnly> },
      { path: "/register", element: ON_PLATFORM ? <Navigate to="/" replace /> : <PublicOnly><RegisterPage /></PublicOnly> },
      {
        element: <Protected><AppLayout /></Protected>,
        children: [
          { path: "/", element: <OverviewPage /> },
          { path: "/dashboards", element: <DashboardsPage /> },
          { path: "/dashboards/:id", element: <DashboardBuilder /> },
          { path: "/reports", element: <ReportsPage /> },
          { path: "/data-sources", element: <DataSourcesPage /> },
          { path: "/workspace", element: <WorkspacePage /> },
          { path: "/workspace/:id", element: <DatasetDetail /> },
          { path: "/modelling", element: <ModellingPage /> },
          { path: "/ai", element: <AIPage /> },
          { path: "/automation", element: <AutomationPage /> },
          { path: "/marketplace", element: <MarketplacePage /> },
          { path: "/admin", element: <AdminPage /> },
          { path: "/settings", element: <SettingsPage /> },
          { path: "*", element: <Navigate to="/" replace /> },
        ],
      },
    ],
  },
], { basename: import.meta.env.BASE_URL.replace(/\/$/, "") || "/" });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
