import { useEffect, useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../stores/auth';
import { Button, Card, Input, Label } from '../components/ui';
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
    <div className="flex h-full items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <h1 className="text-xl font-bold">🍽️ Restaurant Manager</h1>
        <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">Connectez-vous pour continuer.</p>
        {infoMessage && (
          <p className="mt-3 rounded-lg bg-green-50 p-3 text-sm text-green-800 dark:bg-green-950 dark:text-green-200" role="status">
            {infoMessage}
          </p>
        )}
        <form onSubmit={onSubmit} className="mt-4 space-y-3">
          <div>
            <Label>Nom d'utilisateur</Label>
            <Input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
          </div>
          <div>
            <Label>Mot de passe</Label>
            <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
          </div>
          {error && (
            <p className="rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">
              {error}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? 'Connexion…' : 'Se connecter'}
          </Button>
        </form>
        <p className="mt-4 rounded-lg bg-amber-50 p-3 text-xs text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          Développement uniquement — compte de démonstration : <strong>admin</strong> / <strong>Admin123!</strong>
          <span className="block mt-1">Serveur : {API_URL}</span>
        </p>
      </Card>
    </div>
  );
}
