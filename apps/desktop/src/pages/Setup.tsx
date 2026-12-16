import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ApiError, publicApi } from '../api/client';
import { Button, ErrorState, Input, Label, Spinner } from '../components/ui';
import Logo from '../components/Logo';

const STEPS = ['Restaurant', 'Compte administrateur', 'Confirmation'];

/** Assistant de première installation (public, avant tout compte). */
export default function Setup() {
  const navigate = useNavigate();
  const statusQ = useQuery({ queryKey: ['setup-status'], queryFn: publicApi.setupStatus, retry: false });

  const [step, setStep] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [restaurant, setRestaurant] = useState({ name: '', address: '', phone: '', email: '', currency: 'MAD' });
  const [admin, setAdmin] = useState({ username: '', full_name: '', password: '', confirm: '' });

  const initMut = useMutation({
    mutationFn: () =>
      publicApi.setupInitialize({
        restaurant: {
          name: restaurant.name.trim(),
          ...(restaurant.address.trim() ? { address: restaurant.address.trim() } : {}),
          ...(restaurant.phone.trim() ? { phone: restaurant.phone.trim() } : {}),
          ...(restaurant.email.trim() ? { email: restaurant.email.trim() } : {}),
          currency: restaurant.currency.trim() || 'MAD',
        },
        admin: {
          username: admin.username.trim(),
          full_name: admin.full_name.trim(),
          password: admin.password,
        },
      }),
    onSuccess: () =>
      navigate('/login', {
        replace: true,
        state: { message: 'Installation terminée. Connectez-vous avec le compte administrateur créé.' },
      }),
    onError: (e) => {
      if (e instanceof ApiError && e.status === 409) {
        setError('Le système est déjà installé. Connectez-vous avec le compte existant.');
      } else {
        setError(e instanceof Error ? e.message : 'Installation impossible.');
      }
    },
  });

  function validateStep(): boolean {
    if (step === 0 && restaurant.name.trim() === '') {
      setError('Le nom du restaurant est obligatoire.');
      return false;
    }
    if (step === 1) {
      if (admin.username.trim() === '') { setError("Le nom d'utilisateur est obligatoire."); return false; }
      if (admin.full_name.trim() === '') { setError('Le nom complet est obligatoire.'); return false; }
      if (admin.password.length < 8) { setError('Le mot de passe doit contenir au moins 8 caractères.'); return false; }
      if (admin.password !== admin.confirm) { setError('Les deux mots de passe ne correspondent pas.'); return false; }
    }
    setError(null);
    return true;
  }

  function onNext(e: FormEvent) {
    e.preventDefault();
    if (!validateStep()) return;
    if (step < 2) setStep(step + 1);
    else initMut.mutate();
  }

  return (
    <div className="flex h-full items-start justify-center overflow-y-auto bg-gradient-to-br from-indigo-600 via-indigo-800 to-slate-900 p-4 py-8">
      <div className="w-full max-w-lg rounded-3xl bg-white p-6 shadow-lift dark:bg-slate-900">
        <Logo name="Première installation" subtitle="Configurez votre restaurant et le compte administrateur." />
        {statusQ.isPending && <Spinner text="Vérification de l'installation…" />}
        {statusQ.isError && <ErrorState error={statusQ.error} onRetry={() => statusQ.refetch()} />}
        {statusQ.data && !statusQ.data.needs_setup && (
          <div className="mt-4 space-y-3 text-sm">
            <p className="rounded-xl bg-green-50 p-3 text-green-800 dark:bg-green-950 dark:text-green-200">
              Le système est déjà configuré
              {statusQ.data.restaurant?.name ? <> pour <strong>{statusQ.data.restaurant.name}</strong></> : ''}.
            </p>
            <Link to="/login" className="inline-block rounded-xl bg-indigo-600 px-3 py-2 font-medium text-white hover:bg-indigo-700">
              Aller à la connexion
            </Link>
          </div>
        )}
        {statusQ.data?.needs_setup && (
          <>
            <ol className="mt-4 flex gap-2 text-xs">
              {STEPS.map((label, i) => (
                <li
                  key={label}
                  className={`rounded-full px-2 py-1 font-medium ${
                    i === step
                      ? 'bg-indigo-600 text-white'
                      : i < step
                        ? 'bg-green-100 text-green-900 dark:bg-green-900 dark:text-green-100'
                        : 'bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
                  }`}
                >
                  {i + 1}. {label}
                </li>
              ))}
            </ol>
            <form onSubmit={onNext} className="mt-4 space-y-3">
              {step === 0 && (
                <>
                  <div>
                    <Label>Nom du restaurant *</Label>
                    <Input value={restaurant.name} onChange={(e) => setRestaurant({ ...restaurant, name: e.target.value })} required />
                  </div>
                  <div>
                    <Label>Adresse</Label>
                    <Input value={restaurant.address} onChange={(e) => setRestaurant({ ...restaurant, address: e.target.value })} />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <Label>Téléphone</Label>
                      <Input value={restaurant.phone} onChange={(e) => setRestaurant({ ...restaurant, phone: e.target.value })} />
                    </div>
                    <div>
                      <Label>E-mail</Label>
                      <Input type="email" value={restaurant.email} onChange={(e) => setRestaurant({ ...restaurant, email: e.target.value })} />
                    </div>
                  </div>
                  <div>
                    <Label>Devise</Label>
                    <Input value={restaurant.currency} onChange={(e) => setRestaurant({ ...restaurant, currency: e.target.value })} placeholder="MAD" />
                  </div>
                </>
              )}
              {step === 1 && (
                <>
                  <div>
                    <Label>Nom d'utilisateur *</Label>
                    <Input value={admin.username} onChange={(e) => setAdmin({ ...admin, username: e.target.value })} autoComplete="username" required />
                  </div>
                  <div>
                    <Label>Nom complet *</Label>
                    <Input value={admin.full_name} onChange={(e) => setAdmin({ ...admin, full_name: e.target.value })} required />
                  </div>
                  <div>
                    <Label>Mot de passe (8 caractères minimum) *</Label>
                    <Input type="password" value={admin.password} onChange={(e) => setAdmin({ ...admin, password: e.target.value })} autoComplete="new-password" required />
                  </div>
                  <div>
                    <Label>Confirmer le mot de passe *</Label>
                    <Input type="password" value={admin.confirm} onChange={(e) => setAdmin({ ...admin, confirm: e.target.value })} autoComplete="new-password" required />
                  </div>
                </>
              )}
              {step === 2 && (
                <dl className="space-y-2 rounded-xl bg-slate-100 p-3 text-sm dark:bg-slate-800">
                  <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Restaurant</dt><dd className="font-medium">{restaurant.name}</dd></div>
                  {restaurant.address && <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Adresse</dt><dd>{restaurant.address}</dd></div>}
                  {restaurant.phone && <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Téléphone</dt><dd>{restaurant.phone}</dd></div>}
                  {restaurant.email && <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">E-mail</dt><dd>{restaurant.email}</dd></div>}
                  <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Devise</dt><dd>{restaurant.currency || 'MAD'}</dd></div>
                  <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Administrateur</dt><dd className="font-medium">{admin.full_name} ({admin.username})</dd></div>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Le compte administrateur créé ici servira à la première connexion. Notez le mot de passe en lieu sûr.
                  </p>
                </dl>
              )}
              {error && (
                <p className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">
                  {error}{' '}
                  {error.includes('déjà installé') && <Link to="/login" className="font-medium underline">Se connecter</Link>}
                </p>
              )}
              <div className="flex gap-2">
                {step > 0 && (
                  <Button type="button" variant="secondary" onClick={() => { setError(null); setStep(step - 1); }}>
                    Retour
                  </Button>
                )}
                <Button type="submit" className="flex-1" disabled={initMut.isPending}>
                  {step < 2 ? 'Continuer' : initMut.isPending ? 'Installation…' : "Terminer l'installation"}
                </Button>
              </div>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
