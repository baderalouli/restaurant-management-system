import { create } from 'zustand';
import { api, setUnauthorizedHandler, TOKEN_KEY } from '../api/client';
import type { User } from '../api/types';

const USER_KEY = 'rms_user';

/**
 * État d'authentification (Zustand).
 * Le jeton est persisté dans localStorage pour le Milestone 1.
 * TODO (futur) : stockage sécurisé Electron (safeStorage / keytar via le
 * processus principal + contextBridge) plutôt que localStorage.
 */
interface AuthState {
  token: string | null;
  user: User | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  clearSession: () => void;
  refreshMe: () => Promise<void>;
  hasPermission: (permission: string) => boolean;
}

function loadUser(): User | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export const useAuth = create<AuthState>((set, get) => ({
  token: localStorage.getItem(TOKEN_KEY),
  user: loadUser(),

  login: async (username, password) => {
    const res = await api.login(username, password);
    localStorage.setItem(TOKEN_KEY, res.access_token);
    localStorage.setItem(USER_KEY, JSON.stringify(res.user));
    set({ token: res.access_token, user: res.user });
  },

  logout: async () => {
    try {
      await api.logout();
    } catch {
      // Même si le serveur est injoignable, on ferme la session locale.
    }
    get().clearSession();
  },

  clearSession: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    set({ token: null, user: null });
  },

  refreshMe: async () => {
    const user = await api.me();
    localStorage.setItem(USER_KEY, JSON.stringify(user));
    set({ user });
  },

  hasPermission: (permission) => {
    const user = get().user;
    if (!user) return false;
    if (user.permissions.includes('*') || user.permissions.includes(permission)) return true;
    return user.roles.some((r) => r.toLowerCase().includes('admin'));
  },
}));

// 401 => session effacée ; le garde de route redirige alors vers /login.
setUnauthorizedHandler(() => {
  if (useAuth.getState().token) useAuth.getState().clearSession();
});
