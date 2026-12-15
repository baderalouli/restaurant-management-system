import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../stores/auth';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { useRealtime } from '../lib/useRealtime';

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
  /** Permission requise ; undefined = toujours visible (le backend contrôle l'accès). */
  permission?: string;
}

const NAV: NavItem[] = [
  { to: '/', label: 'Tableau de bord' },
  { to: '/pos', label: 'Point de vente' },
  { to: '/commandes', label: 'Commandes' },
  { to: '/cuisine', label: 'Cuisine' },
  { to: '/produits', label: 'Produits' },
  { to: '/tables', label: 'Plan de salle', permission: 'tables.view' },
  { to: '/reservations', label: 'Réservations', permission: 'reservations.view' },
  { to: '/stock', label: 'Stock', permission: 'inventory.view' },
  { to: '/recettes', label: 'Recettes', permission: 'recipes.view' },
  { to: '/fournisseurs', label: 'Fournisseurs & achats', permission: 'suppliers.view' },
  { to: '/qr', label: 'QR codes', permission: 'qr.view' },
  { to: '/caisse', label: 'Caisse', permission: 'cash.view' },
  { to: '/clients', label: 'Clients', permission: 'customers.view' },
  { to: '/livraison', label: 'Livraison', permission: 'delivery.view' },
  { to: '/employes', label: 'Employés', permission: 'employees.view' },
  { to: '/rapports', label: 'Rapports', permission: 'reports.view' },
  { to: '/notifications', label: 'Notifications', permission: 'notifications.view' },
  { to: '/sauvegardes', label: 'Sauvegardes', permission: 'backups.view' },
  { to: '/audit', label: 'Audit', permission: 'audit.view' },
  { to: '/parametres', label: 'Paramètres / Compte' },
];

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

  return (
    <div className="flex h-full">
      <aside className="flex w-60 shrink-0 flex-col border-r border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900">
        <div className="border-b border-stone-200 p-4 dark:border-stone-800">
          <p className="text-lg font-bold">🍽️ Restaurant Manager</p>
          {user && (
            <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">
              {user.full_name || user.username}
              {user.roles.length > 0 && <span className="block text-xs">{user.roles.join(', ')}</span>}
            </p>
          )}
        </div>
        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `block rounded-lg px-3 py-2 text-sm font-medium ${
                  isActive
                    ? 'bg-amber-600 text-white'
                    : 'text-stone-700 hover:bg-stone-100 dark:text-stone-300 dark:hover:bg-stone-800'
                }`
              }
            >
              {item.label}
              {item.to === '/notifications' && unread > 0 && (
                <span className="ml-2 rounded-full bg-red-600 px-2 py-0.5 text-xs font-bold text-white">{unread}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="space-y-2 border-t border-stone-200 p-3 dark:border-stone-800">
          <p className="px-1 text-xs text-stone-500 dark:text-stone-400" role="status">
            {realtimeStatus === 'connected'
              ? '🟢 Temps réel connecté'
              : realtimeStatus === 'connecting'
                ? '🟡 Temps réel : connexion…'
                : '🔴 Temps réel déconnecté — actualisation automatique (polling)'}
          </p>
          <button
            onClick={toggle}
            className="w-full rounded-lg bg-stone-200 px-3 py-2 text-sm font-medium text-stone-900 hover:bg-stone-300 dark:bg-stone-800 dark:text-stone-100 dark:hover:bg-stone-700"
          >
            {dark ? '☀️ Mode clair' : '🌙 Mode sombre'}
          </button>
          <button
            onClick={async () => {
              await logout();
              navigate('/login');
            }}
            className="w-full rounded-lg bg-stone-200 px-3 py-2 text-sm font-medium text-stone-900 hover:bg-stone-300 dark:bg-stone-800 dark:text-stone-100 dark:hover:bg-stone-700"
          >
            Se déconnecter
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto p-6">
        <Outlet />
      </main>
    </div>
  );
}
