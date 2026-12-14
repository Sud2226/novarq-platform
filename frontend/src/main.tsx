import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode, useEffect, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { Navigate, Outlet, RouterProvider, createBrowserRouter } from "react-router-dom";
import { AppLayout } from "./components/Layout";
import { Spinner, ToastProvider } from "./components/ui";
import "./index.css";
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
      { path: "/login", element: <PublicOnly><LoginPage /></PublicOnly> },
      { path: "/register", element: <PublicOnly><RegisterPage /></PublicOnly> },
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
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
