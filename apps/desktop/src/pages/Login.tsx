import { useEffect, useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../stores/auth';
import { Button, Input, Label } from '../components/ui';
import Logo from '../components/Logo';
import { API_URL, publicApi } from '../api/client';

export default function Login() {
  const token = useAuth((s) => s.token);
  const login = useAuth((s) => s.login);
  const navigate = useNavigate();
  const location = useLocation();
  const infoMessage = (location.state as { message?: string } | null)?.message;
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Première installation : si aucun compte n'existe, direction l'assistant.
  // Serveur injoignable => on n'empêche pas l'affichage du formulaire.
  useEffect(() => {
    if (token) return;
    let cancelled = false;
    publicApi.setupStatus()
      .then((st) => { if (!cancelled && st.needs_setup) navigate('/setup', { replace: true }); })
      .catch(() => { /* backend injoignable : la connexion reste possible à tenter */ });
    return () => { cancelled = true; };
  }, [token, navigate]);

  if (token) return <Navigate to="/" replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(username.trim(), password);
      navigate('/');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Connexion impossible.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex h-full items-center justify-center bg-gradient-to-br from-indigo-600 via-indigo-800 to-slate-900 p-4">
      <div className="w-full max-w-sm rounded-3xl bg-white p-6 shadow-lift dark:bg-slate-900">
        <Logo subtitle="Connectez-vous pour continuer." />
        {infoMessage && (
          <p className="mt-4 rounded-xl bg-green-50 p-3 text-sm text-green-800 dark:bg-green-950 dark:text-green-200" role="status">
            {infoMessage}
          </p>
        )}
        <form onSubmit={onSubmit} className="mt-5 space-y-3">
          <div>
            <Label>Nom d'utilisateur</Label>
            <Input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
          </div>
          <div>
            <Label>Mot de passe</Label>
            <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
          </div>
          {error && (
            <p className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">
              {error}
            </p>
          )}
          <Button type="submit" className="w-full py-2.5" disabled={busy}>
            {busy ? 'Connexion…' : 'Se connecter'}
          </Button>
        </form>
        <p className="mt-4 rounded-xl bg-amber-50 p-3 text-xs text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          Développement uniquement — compte de démonstration : <strong>admin</strong> / <strong>Admin123!</strong>
          <span className="block mt-1">Serveur : {API_URL}</span>
        </p>
      </div>
    </div>
  );
}
