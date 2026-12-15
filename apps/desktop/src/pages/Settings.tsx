import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { useAuth } from '../stores/auth';
import { Badge, Button, Card, ErrorState, Input, Label, PageTitle, Spinner } from '../components/ui';

export default function Settings() {
  const navigate = useNavigate();
  const logout = useAuth((s) => s.logout);
  const cachedUser = useAuth((s) => s.user);
  const meQ = useQuery({ queryKey: ['me'], queryFn: api.me });
  const user = meQ.data ?? cachedUser;

  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const changeMut = useMutation({
    mutationFn: () => api.changePassword(current, next),
    onSuccess: () => {
      setCurrent(''); setNext(''); setConfirm('');
      setMessage({ ok: true, text: 'Mot de passe modifié avec succès.' });
    },
    onError: (e) => setMessage({ ok: false, text: e instanceof Error ? e.message : 'Modification impossible.' }),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (next !== confirm) {
      setMessage({ ok: false, text: 'Les deux nouveaux mots de passe ne correspondent pas.' });
      return;
    }
    setMessage(null);
    changeMut.mutate();
  }

  return (
    <div>
      <PageTitle>Paramètres / Compte</PageTitle>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-semibold">Utilisateur actuel</h2>
          {meQ.isPending && !cachedUser && <Spinner />}
          {meQ.isError && <ErrorState error={meQ.error} onRetry={() => meQ.refetch()} />}
          {user && (
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-stone-500 dark:text-stone-400">Nom complet</dt><dd className="font-medium">{user.full_name || '—'}</dd></div>
              <div className="flex justify-between"><dt className="text-stone-500 dark:text-stone-400">Nom d'utilisateur</dt><dd className="font-medium">{user.username}</dd></div>
              <div>
                <dt className="mb-1 text-stone-500 dark:text-stone-400">Rôles</dt>
                <dd className="flex flex-wrap gap-1">
                  {user.roles.length === 0 ? '—' : user.roles.map((r) => <Badge key={r} tone="amber">{r}</Badge>)}
                </dd>
              </div>
              <div>
                <dt className="mb-1 text-stone-500 dark:text-stone-400">Permissions</dt>
                <dd className="flex flex-wrap gap-1">
                  {user.permissions.length === 0 ? '—' : user.permissions.map((p) => <Badge key={p}>{p}</Badge>)}
                </dd>
              </div>
            </dl>
          )}
          <Button
            variant="secondary"
            className="mt-4"
            onClick={async () => { await logout(); navigate('/login'); }}
          >
            Se déconnecter
          </Button>
        </Card>

        <Card>
          <h2 className="mb-3 font-semibold">Changer le mot de passe</h2>
          <form onSubmit={onSubmit} className="space-y-3">
            <div>
              <Label>Mot de passe actuel</Label>
              <Input type="password" value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" required />
            </div>
            <div>
              <Label>Nouveau mot de passe</Label>
              <Input type="password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" required />
            </div>
            <div>
              <Label>Confirmer le nouveau mot de passe</Label>
              <Input type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" required />
            </div>
            {message && (
              <p
                role="alert"
                className={`rounded-lg p-3 text-sm ${message.ok ? 'bg-green-50 text-green-800 dark:bg-green-950 dark:text-green-200' : 'bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-200'}`}
              >
                {message.text}
              </p>
            )}
            <Button type="submit" disabled={changeMut.isPending}>
              {changeMut.isPending ? 'Modification…' : 'Modifier le mot de passe'}
            </Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
