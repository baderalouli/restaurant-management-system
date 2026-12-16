import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { useAuth } from '../stores/auth';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';
import type { HardwareConfig, PrintJob, RestaurantProfile } from '../api/types';
import { formatDateTime } from '../lib/format';

const TEXTAREA_CLS = 'w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-indigo-600 focus:ring-2 focus:ring-indigo-200 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:focus:ring-indigo-900';

function Msg({ msg }: { msg: { ok: boolean; text: string } | null }) {
  if (!msg) return null;
  return (
    <p role="alert" className={`rounded-xl p-3 text-sm ${msg.ok ? 'bg-green-50 text-green-800 dark:bg-green-950 dark:text-green-200' : 'bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-200'}`}>
      {msg.text}
    </p>
  );
}

export function printJobMessage(job: PrintJob): { ok: boolean; text: string } {
  if (job.status === 'SIMULATED') {
    return { ok: true, text: `Simulation — aucun ticket réel imprimé (tâche n°${job.id}).` };
  }
  if (job.status === 'SENT') return { ok: true, text: `Ticket envoyé à l'imprimante (tâche n°${job.id}).` };
  return { ok: false, text: `Échec d'impression (tâche n°${job.id})${job.error ? ` : ${job.error}` : ''}.` };
}

function jobStatusBadge(job: PrintJob) {
  if (job.status === 'SIMULATED') return <Badge tone="amber">Simulation</Badge>;
  if (job.status === 'SENT') return <Badge tone="green">Envoyé</Badge>;
  return <Badge tone="red">Échec</Badge>;
}

function RestaurantProfileSection() {
  const queryClient = useQueryClient();
  const q = useQuery({ queryKey: ['restaurant-profile'], queryFn: api.restaurantProfile });
  const [form, setForm] = useState<RestaurantProfile | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => { if (q.data && form === null) setForm(q.data); }, [q.data, form]);
  const mut = useMutation({
    mutationFn: () => api.updateRestaurantProfile(form ?? {}),
    onSuccess: (data) => {
      setForm(data);
      setMsg({ ok: true, text: 'Profil du restaurant enregistré.' });
      queryClient.invalidateQueries({ queryKey: ['restaurant-profile'] });
    },
    onError: (e) => setMsg({ ok: false, text: e instanceof Error ? e.message : 'Enregistrement impossible.' }),
  });
  const set = (k: keyof RestaurantProfile, v: string) =>
    setForm((f) => (f ? { ...f, [k]: v } : f));
  return (
    <Card>
      <h2 className="mb-3 font-semibold">Profil du restaurant</h2>
      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {form && (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (form.name.trim() === '') { setMsg({ ok: false, text: 'Le nom du restaurant est obligatoire.' }); return; }
            setMsg(null); mut.mutate();
          }}
        >
          <div><Label>Nom *</Label><Input value={form.name} onChange={(e) => set('name', e.target.value)} required /></div>
          <div><Label>Adresse</Label><Input value={form.address ?? ''} onChange={(e) => set('address', e.target.value)} /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><Label>Téléphone</Label><Input value={form.phone ?? ''} onChange={(e) => set('phone', e.target.value)} /></div>
            <div><Label>E-mail</Label><Input type="email" value={form.email ?? ''} onChange={(e) => set('email', e.target.value)} /></div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><Label>Devise</Label><Input value={form.currency} onChange={(e) => set('currency', e.target.value)} placeholder="MAD" /></div>
            <div><Label>Pied de ticket</Label><Input value={form.receipt_footer ?? ''} onChange={(e) => set('receipt_footer', e.target.value)} placeholder="Merci de votre visite !" /></div>
          </div>
          <Msg msg={msg} />
          <Button type="submit" disabled={mut.isPending}>{mut.isPending ? 'Enregistrement…' : 'Enregistrer le profil'}</Button>
        </form>
      )}
    </Card>
  );
}

function HardwareSection({ canPrint, canManage }: { canPrint: boolean; canManage: boolean }) {
  const queryClient = useQueryClient();
  const statusQ = useQuery({ queryKey: ['hardware-status'], queryFn: api.hardwareStatus });
  const configQ = useQuery({ queryKey: ['hardware-config'], queryFn: api.hardwareConfig, enabled: canManage });
  const [form, setForm] = useState<HardwareConfig | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => { if (configQ.data && form === null) setForm(configQ.data); }, [configQ.data, form]);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['hardware-status'] });
    queryClient.invalidateQueries({ queryKey: ['hardware-config'] });
  };
  const onJob = (job: PrintJob) => { setMsg(printJobMessage(job)); invalidate(); };
  const onErr = (e: unknown) => setMsg({ ok: false, text: e instanceof Error ? e.message : 'Action impossible.' });

  const testMut = useMutation({ mutationFn: api.hardwareTestPrint, onSuccess: onJob, onError: onErr });
  const drawerMut = useMutation({ mutationFn: api.openCashDrawer, onSuccess: onJob, onError: onErr });
  const saveMut = useMutation({
    mutationFn: () => api.updateHardwareConfig(form as HardwareConfig),
    onSuccess: (data) => { setForm(data); setMsg({ ok: true, text: 'Configuration matériel enregistrée.' }); invalidate(); },
    onError: onErr,
  });

  const st = statusQ.data;
  const printerLine = (label: string, p?: { host: string | null; port: number | null; configured: boolean }) => (
    <div className="flex justify-between">
      <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
      <dd className="font-medium">{p?.configured ? `${p.host ?? ''}:${p.port ?? ''}` : 'Non configurée'}</dd>
    </div>
  );

  return (
    <Card>
      <h2 className="mb-3 font-semibold">Matériel — imprimantes & tiroir-caisse</h2>
      {statusQ.isPending && <Spinner />}
      {statusQ.isError && <ErrorState error={statusQ.error} onRetry={() => statusQ.refetch()} />}
      {st && (
        <>
          {st.mode === 'simulated' && (
            <p className="mb-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200" role="status">
              Simulation — aucun ticket réel imprimé. Les impressions sont enregistrées comme tâches simulées.
            </p>
          )}
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between">
              <dt className="text-slate-500 dark:text-slate-400">Mode</dt>
              <dd>{st.mode === 'simulated' ? <Badge tone="amber">Simulation</Badge> : <Badge tone="green">Réseau</Badge>}</dd>
            </div>
            <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Largeur papier</dt><dd className="font-medium">{st.paper_width_mm} mm</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Tiroir-caisse</dt><dd className="font-medium">{st.cash_drawer_enabled ? 'Activé' : 'Désactivé'}</dd></div>
            {printerLine('Imprimante caisse', st.receipt_printer)}
            {printerLine('Imprimante cuisine', st.kitchen_printer)}
          </dl>
          <div className="mt-3 flex flex-wrap gap-2">
            {canPrint && (
              <>
                <Button variant="secondary" disabled={testMut.isPending} onClick={() => testMut.mutate('receipt')}>
                  Test impression caisse
                </Button>
                <Button variant="secondary" disabled={testMut.isPending} onClick={() => testMut.mutate('kitchen')}>
                  Test impression cuisine
                </Button>
              </>
            )}
            {canManage && (
              <Button variant="secondary" disabled={drawerMut.isPending} onClick={() => drawerMut.mutate()}>
                Ouvrir le tiroir-caisse
              </Button>
            )}
          </div>
          <div className="mt-3"><Msg msg={msg} /></div>
          <h3 className="mb-2 mt-4 text-sm font-semibold">Dernières tâches d'impression</h3>
          {st.recent_jobs.length === 0 ? (
            <EmptyState text="Aucune tâche d'impression pour le moment." />
          ) : (
            <ul className="divide-y divide-slate-200 text-sm dark:divide-slate-800">
              {st.recent_jobs.map((job) => (
                <li key={job.id} className="flex flex-wrap items-center gap-2 py-2">
                  <span className="font-medium">#{job.id} {job.kind}</span>
                  <Badge>{job.target}</Badge>
                  {jobStatusBadge(job)}
                  <span className="text-slate-500 dark:text-slate-400">{formatDateTime(job.created_at)}</span>
                  {job.error && <span className="text-red-700 dark:text-red-300">{job.error}</span>}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {canManage && (
        <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
          <h3 className="mb-3 text-sm font-semibold">Configuration</h3>
          {configQ.isPending && <Spinner />}
          {configQ.isError && <ErrorState error={configQ.error} onRetry={() => configQ.refetch()} />}
          {form && (
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setMsg(null); saveMut.mutate(); }}>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label>Mode</Label>
                  <Select value={form.mode} className="w-full" onChange={(e) => setForm({ ...form, mode: e.target.value as HardwareConfig['mode'] })}>
                    <option value="simulated">Simulation</option>
                    <option value="network">Réseau (ESC/POS)</option>
                  </Select>
                </div>
                <div>
                  <Label>Largeur papier</Label>
                  <Select value={form.paper_width_mm} className="w-full" onChange={(e) => setForm({ ...form, paper_width_mm: Number(e.target.value) as 58 | 80 })}>
                    <option value={58}>58 mm</option>
                    <option value={80}>80 mm</option>
                  </Select>
                </div>
              </div>
              <div className="grid grid-cols-[1fr_110px] gap-3">
                <div><Label>Imprimante caisse — adresse</Label><Input value={form.printer_host ?? ''} onChange={(e) => setForm({ ...form, printer_host: e.target.value || null })} placeholder="192.168.1.50" /></div>
                <div><Label>Port</Label><Input type="number" min="1" max="65535" value={form.printer_port ?? ''} onChange={(e) => setForm({ ...form, printer_port: e.target.value ? Number(e.target.value) : null })} placeholder="9100" /></div>
              </div>
              <div className="grid grid-cols-[1fr_110px] gap-3">
                <div><Label>Imprimante cuisine — adresse</Label><Input value={form.kitchen_printer_host ?? ''} onChange={(e) => setForm({ ...form, kitchen_printer_host: e.target.value || null })} placeholder="192.168.1.51" /></div>
                <div><Label>Port</Label><Input type="number" min="1" max="65535" value={form.kitchen_printer_port ?? ''} onChange={(e) => setForm({ ...form, kitchen_printer_port: e.target.value ? Number(e.target.value) : null })} placeholder="9100" /></div>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.cash_drawer_enabled} onChange={(e) => setForm({ ...form, cash_drawer_enabled: e.target.checked })} />
                Tiroir-caisse activé
              </label>
              <Button type="submit" disabled={saveMut.isPending}>{saveMut.isPending ? 'Enregistrement…' : 'Enregistrer la configuration'}</Button>
            </form>
          )}
        </div>
      )}
    </Card>
  );
}

function ReportEmailSection() {
  const queryClient = useQueryClient();
  const q = useQuery({ queryKey: ['report-email-settings'], queryFn: api.reportEmailSettings });
  const [enabled, setEnabled] = useState(false);
  const [recipients, setRecipients] = useState('');
  const [frequency, setFrequency] = useState<'daily' | 'weekly'>('daily');
  const [hour, setHour] = useState(8);
  const [loaded, setLoaded] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    if (q.data && !loaded) {
      setEnabled(q.data.enabled);
      setRecipients(q.data.recipients.join('\n'));
      setFrequency(q.data.frequency);
      setHour(q.data.hour);
      setLoaded(true);
    }
  }, [q.data, loaded]);

  const parseRecipients = () =>
    recipients.split(/[\n,;]+/).map((r) => r.trim()).filter(Boolean);

  const saveMut = useMutation({
    mutationFn: () => api.updateReportEmailSettings({
      enabled, recipients: parseRecipients(), frequency, hour,
    }),
    onSuccess: (data) => {
      setMsg({ ok: true, text: 'Réglages d\'envoi du rapport enregistrés.' });
      queryClient.invalidateQueries({ queryKey: ['report-email-settings'] });
      setRecipients(data.recipients.join('\n'));
    },
    onError: (e) => setMsg({ ok: false, text: e instanceof Error ? e.message : 'Enregistrement impossible.' }),
  });
  const sendMut = useMutation({
    mutationFn: api.sendReportEmailNow,
    onSuccess: (res) => {
      setMsg({
        ok: true,
        text: res.status === 'SIMULATED'
          ? `Simulation — aucun e-mail réel envoyé${res.outbox_file ? ` (fichier déposé : ${res.outbox_file})` : ''}. Destinataires : ${res.recipients.join(', ') || 'aucun'}.`
          : `Rapport envoyé par e-mail à : ${res.recipients.join(', ')}${res.filename ? ` (${res.filename})` : ''}.`,
      });
      queryClient.invalidateQueries({ queryKey: ['report-email-settings'] });
    },
    onError: (e) => setMsg({ ok: false, text: e instanceof Error ? e.message : 'Envoi impossible.' }),
  });

  return (
    <Card>
      <h2 className="mb-3 font-semibold">Rapport par e-mail</h2>
      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); setMsg(null); saveMut.mutate(); }}>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
            Envoi automatique activé
          </label>
          <div>
            <Label>Destinataires (un par ligne ou séparés par des virgules)</Label>
            <textarea className={TEXTAREA_CLS} rows={3} value={recipients} onChange={(e) => setRecipients(e.target.value)} placeholder="patron@restaurant.ma" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Fréquence</Label>
              <Select value={frequency} className="w-full" onChange={(e) => setFrequency(e.target.value as 'daily' | 'weekly')}>
                <option value="daily">Quotidien</option>
                <option value="weekly">Hebdomadaire</option>
              </Select>
            </div>
            <div>
              <Label>Heure d'envoi</Label>
              <Input type="number" min="0" max="23" value={hour} onChange={(e) => setHour(Number(e.target.value))} />
            </div>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Mode d'envoi : {q.data.mode}
            {q.data.last_sent_on ? ` · Dernier envoi : ${q.data.last_sent_on}` : ' · Jamais envoyé'}
          </p>
          <Msg msg={msg} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={saveMut.isPending}>{saveMut.isPending ? 'Enregistrement…' : 'Enregistrer'}</Button>
            <Button type="button" variant="secondary" disabled={sendMut.isPending} onClick={() => { setMsg(null); sendMut.mutate(); }}>
              {sendMut.isPending ? 'Envoi…' : 'Envoyer maintenant'}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}


export default function Settings() {
  const navigate = useNavigate();
  const logout = useAuth((s) => s.logout);
  const cachedUser = useAuth((s) => s.user);
  const meQ = useQuery({ queryKey: ['me'], queryFn: api.me });
  const hasPermission = useAuth((s) => s.hasPermission);
  const canRestaurant = hasPermission('restaurant.manage');
  const canHardwareView = hasPermission('hardware.view');
  const canHardwarePrint = hasPermission('hardware.print');
  const canHardwareManage = hasPermission('hardware.manage');
  const canReportEmail = hasPermission('reports.email');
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
              <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Nom complet</dt><dd className="font-medium">{user.full_name || '—'}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Nom d'utilisateur</dt><dd className="font-medium">{user.username}</dd></div>
              <div>
                <dt className="mb-1 text-slate-500 dark:text-slate-400">Rôles</dt>
                <dd className="flex flex-wrap gap-1">
                  {user.roles.length === 0 ? '—' : user.roles.map((r) => <Badge key={r} tone="amber">{r}</Badge>)}
                </dd>
              </div>
              <div>
                <dt className="mb-1 text-slate-500 dark:text-slate-400">Permissions</dt>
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
                className={`rounded-xl p-3 text-sm ${message.ok ? 'bg-green-50 text-green-800 dark:bg-green-950 dark:text-green-200' : 'bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-200'}`}
              >
                {message.text}
              </p>
            )}
            <Button type="submit" disabled={changeMut.isPending}>
              {changeMut.isPending ? 'Modification…' : 'Modifier le mot de passe'}
            </Button>
          </form>
        </Card>
        {canRestaurant && <RestaurantProfileSection />}
        {canHardwareView && <HardwareSection canPrint={canHardwarePrint} canManage={canHardwareManage} />}
        {canReportEmail && <ReportEmailSection />}
      </div>
    </div>
  );
}
