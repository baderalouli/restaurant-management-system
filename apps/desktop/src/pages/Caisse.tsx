import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { CashMovementType, CashSession, ZReport } from '../api/types';
import {
  CASH_MOVEMENT_LABELS, CASH_SESSION_STATUS_LABELS, PAYMENT_METHOD_LABELS,
  formatDateTime, formatMAD,
} from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';

function statusBadge(status: string) {
  return (
    <Badge tone={status === 'OPEN' ? 'green' : status === 'CLOSED' ? 'stone' : 'amber'}>
      {CASH_SESSION_STATUS_LABELS[status] ?? status}
    </Badge>
  );
}

function varianceText(v: string | null | undefined) {
  if (v === null || v === undefined) return '—';
  const n = Number(v);
  if (Number.isNaN(n) || n === 0) return formatMAD(v);
  return `${n > 0 ? '+' : '−'}${formatMAD(Math.abs(n))}`;
}

function SummaryGrid({ s }: { s: CashSession }) {
  const rows: [string, string][] = [
    ['Fond de caisse initial', formatMAD(s.opening_float)],
    ['Ventes espèces', formatMAD(s.cash_sales)],
    ['Ventes carte', formatMAD(s.card_sales)],
    ['Ventes mixtes', formatMAD(s.mixed_sales)],
    ['Remboursements', formatMAD(s.refunds)],
    ['Entrées de caisse', formatMAD(s.movements_in)],
    ['Sorties de caisse', formatMAD(s.movements_out)],
    ['Espèces attendues', formatMAD(s.expected_cash)],
  ];
  return (
    <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between border-b border-slate-100 py-1 dark:border-slate-800">
          <dt className="text-slate-500 dark:text-slate-400">{k}</dt><dd className="font-medium">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function ZReportView({ report }: { report: ZReport }) {
  return (
    <div className="print-area rounded-xl border border-dashed border-slate-400 p-4 text-sm dark:border-slate-600">
      <p className="text-center font-bold">Restaurant Manager</p>
      <p className="text-center">Rapport Z — Session de caisse n°{report.id}</p>
      <p className="text-center">
        Ouverte le {formatDateTime(report.opened_at)}
        {report.opened_by_name ? ` par ${report.opened_by_name}` : ''}
      </p>
      {report.closed_at && <p className="text-center">Fermée le {formatDateTime(report.closed_at)}</p>}
      <hr className="my-2 border-dashed" />
      <p className="flex justify-between"><span>Commandes</span><span>{report.orders_count}</span></p>
      {(Object.keys(PAYMENT_METHOD_LABELS) as (keyof typeof PAYMENT_METHOD_LABELS)[]).map((m) => (
        <p key={m} className="flex justify-between">
          <span>Paiements {PAYMENT_METHOD_LABELS[m]}</span>
          <span>{formatMAD(report.payments_by_method?.[m])}</span>
        </p>
      ))}
      <p className="flex justify-between"><span>Remboursements</span><span>{formatMAD(report.refunds_total)}</span></p>
      <hr className="my-2 border-dashed" />
      <p className="flex justify-between"><span>Fond initial</span><span>{formatMAD(report.opening_float)}</span></p>
      <p className="flex justify-between"><span>Entrées / sorties</span>
        <span>{formatMAD(report.movements_in)} / {formatMAD(report.movements_out)}</span></p>
      <p className="flex justify-between font-bold"><span>Espèces attendues</span><span>{formatMAD(report.expected_cash)}</span></p>
      <p className="flex justify-between"><span>Espèces comptées</span><span>{formatMAD(report.counted_cash)}</span></p>
      <p className="flex justify-between font-bold"><span>Écart</span><span>{varianceText(report.variance)}</span></p>
      {report.notes && <p className="mt-2">Notes : {report.notes}</p>}
    </div>
  );
}

export default function Caisse() {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState('');
  const [openForm, setOpenForm] = useState({ opening_float: '', notes: '' });
  const [movement, setMovement] = useState<{ movement_type: CashMovementType; amount: string; reason: string }>(
    { movement_type: 'IN', amount: '', reason: '' });
  const [closeForm, setCloseForm] = useState<{ counted_cash: string; notes: string } | null>(null);
  const [lastClosed, setLastClosed] = useState<CashSession | null>(null);
  const [zReport, setZReport] = useState<ZReport | null>(null);

  const currentQ = useQuery({ queryKey: ['cash-current'], queryFn: api.currentCashSession });
  const historyQ = useQuery({
    queryKey: ['cash-sessions', statusFilter],
    queryFn: () => api.cashSessions(statusFilter || undefined),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['cash-current'] });
    queryClient.invalidateQueries({ queryKey: ['cash-sessions'] });
  };
  const onError = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');
  const onOk = () => { setError(null); invalidate(); };

  const openMut = useMutation({
    mutationFn: () => api.openCashSession(Number(openForm.opening_float), openForm.notes.trim() || undefined),
    onSuccess: () => { setOpenForm({ opening_float: '', notes: '' }); setLastClosed(null); onOk(); },
    onError,
  });
  const movementMut = useMutation({
    mutationFn: (sessionId: number) =>
      api.cashMovement(sessionId, movement.movement_type, Number(movement.amount), movement.reason.trim()),
    onSuccess: () => { setMovement({ ...movement, amount: '', reason: '' }); onOk(); },
    onError,
  });
  const closeMut = useMutation({
    mutationFn: (sessionId: number) =>
      api.closeCashSession(sessionId, Number(closeForm?.counted_cash), closeForm?.notes.trim() || undefined),
    onSuccess: (closed) => { setCloseForm(null); setLastClosed(closed); onOk(); },
    onError,
  });
  const zMut = useMutation({
    mutationFn: (sessionId: number) => api.zReport(sessionId),
    onSuccess: (r) => { setError(null); setZReport(r); },
    onError,
  });

  const current = currentQ.data ?? null;
  const counted = closeForm ? Number(closeForm.counted_cash) : NaN;
  const expected = current ? Number(current.expected_cash) : NaN;
  const previewVariance = Number.isFinite(counted) && Number.isFinite(expected) ? counted - expected : null;

  function onOpen(e: FormEvent) { e.preventDefault(); openMut.mutate(); }
  function onMovement(e: FormEvent) {
    e.preventDefault();
    if (current) movementMut.mutate(current.id);
  }
  function onClose(e: FormEvent) {
    e.preventDefault();
    if (current && closeForm) closeMut.mutate(current.id);
  }

  return (
    <div>
      <PageTitle>Caisse</PageTitle>
      {error && <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      {currentQ.isPending && <Spinner />}
      {currentQ.isError && <ErrorState error={currentQ.error} onRetry={() => currentQ.refetch()} />}

      {currentQ.data === null && (
        <Card className="mb-4">
          <h2 className="mb-1 text-lg font-bold">Aucune session de caisse ouverte</h2>
          <p className="mb-3 text-sm text-slate-500 dark:text-slate-400">
            Ouvrez une session avec le fond de caisse pour commencer à encaisser.
          </p>
          <form onSubmit={onOpen} className="flex flex-wrap items-end gap-2">
              <div>
                <Label>Fond de caisse initial (MAD)</Label>
                <Input type="number" min="0" step="0.01" required className="w-44"
                       value={openForm.opening_float}
                       onChange={(e) => setOpenForm({ ...openForm, opening_float: e.target.value })} />
              </div>
              <div className="min-w-52 flex-1">
                <Label>Notes (optionnel)</Label>
                <Input value={openForm.notes} onChange={(e) => setOpenForm({ ...openForm, notes: e.target.value })} />
              </div>
              <Button type="submit" disabled={openMut.isPending || !(Number(openForm.opening_float) >= 0) || openForm.opening_float === ''}>
                {openMut.isPending ? 'Ouverture…' : 'Ouvrir la session'}
              </Button>
            </form>
        </Card>
      )}

      {current && (
        <Card className="mb-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold">Session en cours n°{current.id}</h2>
            {statusBadge(current.status)}
          </div>
          <p className="mt-1 mb-3 text-sm text-slate-500 dark:text-slate-400">
            Ouverte le {formatDateTime(current.opened_at)}
            {current.opened_by_name ? ` par ${current.opened_by_name}` : ''}
            {current.notes ? ` · ${current.notes}` : ''}
          </p>
          <SummaryGrid s={current} />

            <div className="mt-4 grid gap-4 border-t border-slate-200 pt-4 dark:border-slate-800 lg:grid-cols-2">
              <form onSubmit={onMovement}>
                <h3 className="mb-2 text-sm font-semibold">Mouvement de caisse</h3>
                <div className="flex flex-wrap items-end gap-2">
                  <div>
                    <Label>Type</Label>
                    <Select value={movement.movement_type}
                            onChange={(e) => setMovement({ ...movement, movement_type: e.target.value as CashMovementType })}>
                      {(Object.keys(CASH_MOVEMENT_LABELS) as CashMovementType[]).map((t) => (
                        <option key={t} value={t}>{CASH_MOVEMENT_LABELS[t]}</option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <Label>Montant (MAD)</Label>
                    <Input type="number" min="0" step="0.01" required className="w-32" value={movement.amount}
                           onChange={(e) => setMovement({ ...movement, amount: e.target.value })} />
                  </div>
                  <div className="min-w-40 flex-1">
                    <Label>Motif</Label>
                    <Input required value={movement.reason}
                           onChange={(e) => setMovement({ ...movement, reason: e.target.value })}
                           placeholder="Ex. achat de monnaie" />
                  </div>
                  <Button type="submit" variant="secondary"
                          disabled={movementMut.isPending || !(Number(movement.amount) > 0) || movement.reason.trim() === ''}>
                    {movementMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
                  </Button>
                </div>
              </form>

              <div>
                <h3 className="mb-2 text-sm font-semibold">Fermeture de session</h3>
                {!closeForm ? (
                  <Button variant="danger" onClick={() => setCloseForm({ counted_cash: '', notes: '' })}>
                    Fermer la session…
                  </Button>
                ) : (
                  <form onSubmit={onClose}>
                    <div className="flex flex-wrap items-end gap-2">
                      <div>
                        <Label>Espèces comptées (MAD)</Label>
                        <Input type="number" min="0" step="0.01" required className="w-40" value={closeForm.counted_cash}
                               onChange={(e) => setCloseForm({ ...closeForm, counted_cash: e.target.value })} />
                      </div>
                      <div className="min-w-40 flex-1">
                        <Label>Notes (optionnel)</Label>
                        <Input value={closeForm.notes}
                               onChange={(e) => setCloseForm({ ...closeForm, notes: e.target.value })} />
                      </div>
                    </div>
                    {previewVariance !== null && (
                      <p className="mt-2 text-sm">
                        Espèces attendues : <strong>{formatMAD(current.expected_cash)}</strong>
                        {' · '}Écart :{' '}
                        <strong className={previewVariance === 0 ? 'text-green-700 dark:text-green-400' : 'text-red-700 dark:text-red-400'}>
                          {varianceText(String(previewVariance))}
                        </strong>
                      </p>
                    )}
                    <div className="mt-3 flex gap-2">
                      <Button type="submit" variant="danger"
                              disabled={closeMut.isPending || closeForm.counted_cash === '' || !(Number(closeForm.counted_cash) >= 0)}>
                        {closeMut.isPending ? 'Fermeture…' : 'Confirmer la fermeture'}
                      </Button>
                      <Button type="button" variant="secondary" onClick={() => setCloseForm(null)}>Retour</Button>
                    </div>
                  </form>
                )}
              </div>
            </div>
        </Card>
      )}

      {lastClosed && (
        <Card className="mb-4 border-green-300 dark:border-green-900">
          <h2 className="mb-2 text-lg font-bold">Session n°{lastClosed.id} fermée</h2>
          <SummaryGrid s={lastClosed} />
          <p className="mt-3 text-sm">
            Espèces comptées : <strong>{formatMAD(lastClosed.counted_cash)}</strong>
            {' · '}Écart :{' '}
            <strong className={Number(lastClosed.variance) === 0 ? 'text-green-700 dark:text-green-400' : 'text-red-700 dark:text-red-400'}>
              {varianceText(lastClosed.variance)}
            </strong>
          </p>
          <Button className="mt-3" variant="secondary" disabled={zMut.isPending}
                  onClick={() => zMut.mutate(lastClosed.id)}>
            Voir le rapport Z
          </Button>
        </Card>
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold">Historique des sessions</h2>
        <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filtrer par statut">
          <option value="">Toutes les sessions</option>
          <option value="OPEN">Ouvertes</option>
          <option value="CLOSED">Fermées</option>
        </Select>
        <Button variant="secondary" onClick={() => { historyQ.refetch(); currentQ.refetch(); }}>Actualiser</Button>
      </div>

      {historyQ.isPending && <Spinner />}
      {historyQ.isError && <ErrorState error={historyQ.error} onRetry={() => historyQ.refetch()} />}
      {historyQ.data && historyQ.data.length === 0 && <EmptyState text="Aucune session de caisse pour ce filtre." />}
      {historyQ.data && historyQ.data.length > 0 && (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left dark:border-slate-800">
                <th className="p-3">Session</th><th className="p-3">Statut</th><th className="p-3">Ouverture</th>
                <th className="p-3">Fermeture</th><th className="p-3">Fond initial</th><th className="p-3">Ventes espèces</th>
                <th className="p-3">Attendu</th><th className="p-3">Compté</th><th className="p-3">Écart</th>
                <th className="p-3">Rapport Z</th>
              </tr>
            </thead>
            <tbody>
              {historyQ.data.map((s) => (
                <tr key={s.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                  <td className="p-3 font-medium">n°{s.id}
                    {s.opened_by_name && <span className="block text-xs text-slate-500">{s.opened_by_name}</span>}</td>
                  <td className="p-3">{statusBadge(s.status)}</td>
                  <td className="p-3">{formatDateTime(s.opened_at)}</td>
                  <td className="p-3">{formatDateTime(s.closed_at)}</td>
                  <td className="p-3">{formatMAD(s.opening_float)}</td>
                  <td className="p-3">{formatMAD(s.cash_sales)}</td>
                  <td className="p-3">{formatMAD(s.expected_cash)}</td>
                  <td className="p-3">{formatMAD(s.counted_cash)}</td>
                  <td className="p-3">{varianceText(s.variance)}</td>
                  <td className="p-3">
                    <Button variant="secondary" className="px-2 py-1 text-xs" disabled={zMut.isPending}
                            onClick={() => zMut.mutate(s.id)}>Rapport Z</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      {zReport && (
        <Card className="mt-4">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold">Rapport Z — session n°{zReport.id}</h2>
            <Button onClick={() => window.print()}>Imprimer le rapport Z</Button>
            <Button variant="secondary" onClick={() => setZReport(null)}>Fermer</Button>
          </div>
          <div className="max-w-sm"><ZReportView report={zReport} /></div>
        </Card>
      )}
    </div>
  );
}
