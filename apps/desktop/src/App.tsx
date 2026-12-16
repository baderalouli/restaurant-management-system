import type { ReactNode } from 'react';
import { HashRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useAuth } from './stores/auth';
import Layout from './components/Layout';
import Login from './pages/Login';
import Setup from './pages/Setup';
import Dashboard from './pages/Dashboard';
import Pos from './pages/Pos';
import MesTaches from './pages/MesTaches';
import Orders from './pages/Orders';
import Kitchen from './pages/Kitchen';
import Products from './pages/Products';
import Tables from './pages/Tables';
import Reservations from './pages/Reservations';
import Inventory from './pages/Inventory';
import Recipes from './pages/Recipes';
import Suppliers from './pages/Suppliers';
import QrAdmin from './pages/QrAdmin';
import Notifications from './pages/Notifications';
import PublicMenu from './pages/PublicMenu';
import Settings from './pages/Settings';
import Audit from './pages/Audit';
import Caisse from './pages/Caisse';
import Clients from './pages/Clients';
import Livraison from './pages/Livraison';
import Employes from './pages/Employes';
import Rapports from './pages/Rapports';
import Backups from './pages/Backups';

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 10_000 } },
});

function RequireAuth({ children }: { children: ReactNode }) {
  const token = useAuth((s) => s.token);
  if (!token) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function RequirePermission({ permission, children }: { permission: string; children: ReactNode }) {
  const hasPermission = useAuth((s) => s.hasPermission);
  if (!hasPermission(permission)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  // HashRouter : fonctionne aussi bien en dev (http) que dans Electron (file://).
  return (
    <QueryClientProvider client={queryClient}>
      <HashRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/setup" element={<Setup />} />
          <Route path="/menu/:token" element={<PublicMenu />} />
          <Route
            element={
              <RequireAuth>
                <Layout />
              </RequireAuth>
            }
          >
            <Route index element={<Dashboard />} />
            <Route path="pos" element={<Pos />} />
            <Route path="mes-taches" element={<RequirePermission permission="tasks.view"><MesTaches /></RequirePermission>} />
            <Route path="commandes" element={<Orders />} />
            <Route path="cuisine" element={<Kitchen />} />
            <Route path="produits" element={<Products />} />
            <Route path="tables" element={<RequirePermission permission="tables.view"><Tables /></RequirePermission>} />
            <Route path="stock" element={<RequirePermission permission="inventory.view"><Inventory /></RequirePermission>} />
            <Route path="recettes" element={<RequirePermission permission="recipes.view"><Recipes /></RequirePermission>} />
            <Route path="fournisseurs" element={<RequirePermission permission="suppliers.view"><Suppliers /></RequirePermission>} />
            <Route path="qr" element={<RequirePermission permission="qr.view"><QrAdmin /></RequirePermission>} />
            <Route path="notifications" element={<RequirePermission permission="notifications.view"><Notifications /></RequirePermission>} />
            <Route path="sauvegardes" element={<RequirePermission permission="backups.view"><Backups /></RequirePermission>} />
            <Route path="reservations" element={<RequirePermission permission="reservations.view"><Reservations /></RequirePermission>} />
            <Route
              path="audit"
              element={
                <RequirePermission permission="audit.view">
                  <Audit />
                </RequirePermission>
              }
            />
            <Route path="caisse" element={<RequirePermission permission="cash.view"><Caisse /></RequirePermission>} />
            <Route path="clients" element={<RequirePermission permission="customers.view"><Clients /></RequirePermission>} />
            <Route path="livraison" element={<RequirePermission permission="delivery.view"><Livraison /></RequirePermission>} />
            <Route path="employes" element={<RequirePermission permission="employees.view"><Employes /></RequirePermission>} />
            <Route path="rapports" element={<RequirePermission permission="reports.view"><Rapports /></RequirePermission>} />
            <Route path="parametres" element={<Settings />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </HashRouter>
    </QueryClientProvider>
  );
}
