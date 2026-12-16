import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../stores/auth';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { useRealtime } from '../lib/useRealtime';
import { Icon, type IconName } from './icons';
import Logo from './Logo';

const THEME_KEY = 'rms_theme';

function useTheme() {
  const [dark, setDark] = useState(() => {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved) return saved === 'dark';
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false;
  });
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem(THEME_KEY, dark ? 'dark' : 'light');
  }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  /** Permission requise ; undefined = toujours visible (le backend contrôle l'accès). */
  permission?: string;
}

const NAV: NavItem[] = [
  { to: '/', label: 'Tableau de bord', icon: 'dashboard' },
  { to: '/pos', label: 'Point de vente', icon: 'pos' },
  { to: '/mes-taches', label: 'Mes tâches', icon: 'tasks', permission: 'tasks.view' },
  { to: '/commandes', label: 'Commandes', icon: 'orders' },
  { to: '/cuisine', label: 'Cuisine', icon: 'kitchen' },
  { to: '/produits', label: 'Produits', icon: 'products' },
  { to: '/tables', label: 'Plan de salle', icon: 'tables', permission: 'tables.view' },
  { to: '/reservations', label: 'Réservations', icon: 'reservations', permission: 'reservations.view' },
  { to: '/stock', label: 'Stock', icon: 'stock', permission: 'inventory.view' },
  { to: '/recettes', label: 'Recettes', icon: 'recipes', permission: 'recipes.view' },
  { to: '/fournisseurs', label: 'Fournisseurs & achats', icon: 'suppliers', permission: 'suppliers.view' },
  { to: '/qr', label: 'QR codes', icon: 'qr', permission: 'qr.view' },
  { to: '/caisse', label: 'Caisse', icon: 'caisse', permission: 'cash.view' },
  { to: '/clients', label: 'Clients', icon: 'clients', permission: 'customers.view' },
  { to: '/livraison', label: 'Livraison', icon: 'livraison', permission: 'delivery.view' },
  { to: '/employes', label: 'Employés', icon: 'employes', permission: 'employees.view' },
  { to: '/rapports', label: 'Rapports', icon: 'rapports', permission: 'reports.view' },
  { to: '/notifications', label: 'Notifications', icon: 'notifications', permission: 'notifications.view' },
  { to: '/sauvegardes', label: 'Sauvegardes', icon: 'sauvegardes', permission: 'backups.view' },
  { to: '/audit', label: 'Audit', icon: 'audit', permission: 'audit.view' },
  { to: '/parametres', label: 'Paramètres / Compte', icon: 'parametres' },
];

const REALTIME: Record<string, { dot: string; label: string }> = {
  connected: { dot: 'bg-green-500', label: 'Temps réel connecté' },
  connecting: { dot: 'bg-amber-400 animate-pulse', label: 'Temps réel : connexion…' },
  disconnected: {
    dot: 'bg-red-500',
    label: 'Temps réel déconnecté — actualisation automatique (polling)',
  },
};

export default function Layout() {
  const { dark, toggle } = useTheme();
  const user = useAuth((s) => s.user);
  const token = useAuth((s) => s.token);
  const realtimeStatus = useRealtime(token);
  const hasPermission = useAuth((s) => s.hasPermission);
  const logout = useAuth((s) => s.logout);
  const navigate = useNavigate();

  const items = NAV.filter((item) => !item.permission || hasPermission(item.permission));
  const notifQ = useQuery({
    queryKey: ['notifications'], queryFn: api.notifications,
    refetchInterval: 15_000, enabled: Boolean(user),
  });
  const unread = notifQ.data?.unread_count ?? 0;
  const canViewTasks = hasPermission('tasks.view');
  const tasksQ = useQuery({
    queryKey: ['tasks', 'me'], queryFn: api.tasksMe,
    refetchInterval: 15_000, enabled: Boolean(user) && canViewTasks, retry: false,
  });
  const tasksBadge = tasksQ.data
    ? (tasksQ.data.counts?.qr_to_confirm ?? tasksQ.data.qr_to_confirm?.length ?? 0)
      + (tasksQ.data.counts?.ready_to_serve ?? tasksQ.data.ready_to_serve?.length ?? 0)
      + (tasksQ.data.counts?.reservations ?? tasksQ.data.reservations_to_seat?.length ?? 0)
      + (tasksQ.data.counts?.unassigned ?? tasksQ.data.unassigned_pool?.length ?? 0)
    : 0;
  const realtime = REALTIME[realtimeStatus] ?? REALTIME.disconnected;

  return (
    <div className="fixed inset-0 flex overflow-hidden">
      {/* Sidebar sombre slate-900, comme l'ERP */}
      <aside className="flex h-full min-h-0 w-[260px] shrink-0 flex-col overflow-hidden bg-slate-900 text-slate-200 shadow-lift">
        <div className="border-b border-slate-800 p-4">
          <Logo dark subtitle="Gestion de restaurant" />
          {user && (
            <div className="mt-4 flex items-center gap-3 rounded-xl bg-slate-800/70 px-3 py-2">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-sm font-bold text-white">
                {(user.full_name || user.username).trim().charAt(0).toUpperCase()}
              </span>
              <p className="min-w-0 text-sm">
                <span className="block truncate font-medium text-white">
                  {user.full_name || user.username}
                </span>
                {user.roles.length > 0 && (
                  <span className="block truncate text-xs text-slate-400">{user.roles.join(', ')}</span>
                )}
              </p>
            </div>
          )}
        </div>
        <nav className="sidebar-scroll min-h-0 flex-1 overscroll-contain space-y-1 overflow-y-auto p-3">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition ${
                  isActive
                    ? 'bg-indigo-600 text-white shadow-soft'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`
              }
            >
              <Icon name={item.icon} className="h-5 w-5 shrink-0" />
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
              {item.to === '/notifications' && unread > 0 && (
                <span className="rounded-full bg-red-600 px-2 py-0.5 text-xs font-bold text-white">{unread}</span>
              )}
              {item.to === '/mes-taches' && tasksBadge > 0 && (
                <span className="rounded-full bg-amber-500 px-2 py-0.5 text-xs font-bold text-white" aria-label={`${tasksBadge} tâche(s) à traiter`}>{tasksBadge}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="space-y-2 border-t border-slate-800 p-3">
          <p className="flex items-center gap-2 px-1 text-xs text-slate-400" role="status">
            <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${realtime.dot}`} aria-hidden="true" />
            <span>{realtime.label}</span>
          </p>
          <button
            onClick={toggle}
            className="flex w-full items-center gap-3 rounded-xl bg-slate-800 px-3 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-700 hover:text-white"
          >
            <Icon name={dark ? 'sun' : 'moon'} className="h-5 w-5" />
            {dark ? 'Mode clair' : 'Mode sombre'}
          </button>
          <button
            onClick={async () => {
              await logout();
              navigate('/login');
            }}
            className="flex w-full items-center gap-3 rounded-xl bg-slate-800 px-3 py-2 text-sm font-medium text-slate-200 transition hover:bg-slate-700 hover:text-white"
          >
            <Icon name="logout" className="h-5 w-5" />
            Se déconnecter
          </button>
        </div>
      </aside>
      <main className="h-full min-w-0 flex-1 overflow-y-auto overscroll-contain p-6">
        <Outlet />
      </main>
    </div>
  );
}
