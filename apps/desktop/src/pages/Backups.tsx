import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, downloadBackup, importBackup } from '../api/client';
import type { BackupRecord } from '../api/types';
import { formatDateTime } from '../lib/format';
import { useAuth } from '../stores/auth';
import {
  Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle,
  Spinner,
} from '../components/ui';

const KIND_LABELS: Record<string, string> = {
  MANUAL: 'Manuelle', SCHEDULED: 'Automatique', SAFEGUARD: 'Copie de sécurité',
  IMPORTED: 'Importée',
};

function formatSize(bytes: number | null): string {
  if (bytes === null) return '—';
  if (bytes < 1024) return `${bytes} o`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} Ko`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} Mo`;
}

export default function Backups() {
  const qc = useQueryClient();
  const hasPermission = useAuth((s) => s.hasPermission);
  const canManage = hasPermission('backups.manage');
  const canRestore = hasPermission('backups.restore');
  const q = useQuery({ queryKey: ['backups'], queryFn: api.backups });
  const [restoreTarget, setRestoreTarget] = useState<BackupRecord | null>(null);
  const [confirmation, setConfirmation] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const [intervalHours, setIntervalHours] = useState('');
  const [retention, setRetention] = useState('');

  const invalidate = () => qc.invalidateQueries({ queryKey: ['backups'] });
  const createMut = useMutation({
    mutationFn: api.createBackup,
    onSuccess: (b) => {
      setNotice(`Sauvegarde ${b.filename} créée et vérifiée.`);
      invalidate();
    },
  });
  const verifyMut = useMutation({
    mutationFn: api.verifyBackup,
    onSuccess: () => { setNotice('Sauvegarde vérifiée : intégrité OK.'); invalidate(); },
    onError: invalidate,
  });
  const deleteMut = useMutation({
    mutationFn: api.deleteBackup, onSuccess: invalidate,
  });
  const settingsMut = useMutation({
    mutationFn: api.updateBackupSettings, onSuccess: invalidate,
  });
  const importMut = useMutation({
    mutationFn: importBackup,
    onSuccess: (b) => {
      setNotice(`Sauvegarde ${b.filename} importée et vérifiée.`);
      invalidate();
    },
  });
  const restoreMut = useMutation({
    mutationFn: () => api.restoreBackup(restoreTarget!.id, confirmation),
    onSuccess: (res) => {
      setNotice(
        `Restauration terminée. Copie de sécurité de l'ancienne base : ${res.safeguard_filename}. ` +
        'Reconnectez-vous si nécessaire.');
      setRestoreTarget(null);
      setConfirmation('');
      qc.invalidateQueries();
    },
  });

  const settings = q.data?.settings;

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <PageTitle>Sauvegardes</PageTitle>
        <div className="flex gap-2">
          {canRestore && (
            <label className="cursor-pointer rounded-xl bg-slate-200 px-3 py-2 text-sm font-medium text-slate-900 hover:bg-slate-300 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700">
              {importMut.isPending ? 'Import en cours…' : 'Importer une sauvegarde'}
              <input type="file" accept=".zip,.enc" className="hidden"
                disabled={importMut.isPending}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) importMut.mutate(f);
                  e.target.value = '';
                }} />
            </label>
          )}
          {canManage && (
            <Button disabled={createMut.isPending} onClick={() => createMut.mutate()}>
              {createMut.isPending ? 'Sauvegarde en cours…' : 'Créer une sauvegarde maintenant'}
            </Button>
          )}
        </div>
      </div>
      <p className="mb-4 text-sm text-slate-500 dark:text-slate-400">
        Chaque sauvegarde est vérifiée (intégrité + empreinte SHA-256) avant
        d'être marquée réussie. Une restauration crée d'abord une copie de
        sécurité vérifiée de la base actuelle.
      </p>
      {notice && (
        <p className="mb-4 rounded-xl border border-green-300 bg-green-50 p-3 text-sm text-green-800 dark:border-green-900 dark:bg-green-950 dark:text-green-200">
          {notice}
        </p>
      )}
      {[createMut, verifyMut, deleteMut, settingsMut, restoreMut, importMut].map(
        (m, i) => m.isError && <ErrorState key={i} error={m.error} />)}

      {settings && canManage && (
        <Card className="mb-4">
          <h2 className="mb-2 font-semibold">Sauvegarde automatique</h2>
          <p className="mb-3 text-sm text-slate-500 dark:text-slate-400">
            {settings.backup_enabled
              ? `Activée : toutes les ${settings.backup_interval_hours} h, ` +
                `${settings.backup_retention_count} sauvegardes conservées.`
              : 'Désactivée.'}
            {settings.encryption_enabled
              ? ' Chiffrement des archives : activé.'
              : ' Chiffrement des archives : non configuré (BACKUP_ENCRYPTION_KEY).'}
          </p>
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <Label>Intervalle (heures)</Label>
              <Input type="number" min={1} className="w-28"
                placeholder={String(settings.backup_interval_hours)}
                value={intervalHours}
                onChange={(e) => setIntervalHours(e.target.value)} />
            </div>
            <div>
              <Label>Sauvegardes conservées</Label>
              <Input type="number" min={1} className="w-28"
                placeholder={String(settings.backup_retention_count)}
                value={retention}
                onChange={(e) => setRetention(e.target.value)} />
            </div>
            <Button variant="secondary" disabled={settingsMut.isPending}
              onClick={() => settingsMut.mutate({
                ...(intervalHours ? { backup_interval_hours: Number(intervalHours) } : {}),
                ...(retention ? { backup_retention_count: Number(retention) } : {}),
              })}>
              Enregistrer
            </Button>
            <Button variant="secondary" disabled={settingsMut.isPending}
              onClick={() => settingsMut.mutate(
                { backup_enabled: !settings.backup_enabled })}>
              {settings.backup_enabled ? 'Désactiver' : 'Activer'} l'automatique
            </Button>
          </div>
        </Card>
      )}

      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && q.data.items.length === 0 && (
        <EmptyState text="Aucune sauvegarde pour le moment." />
      )}
      <div className="space-y-2">
        {(q.data?.items ?? []).map((b) => (
          <Card key={b.id}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold break-all">
                {b.filename ?? `Sauvegarde #${b.id}`}
              </h3>
              <span className="flex gap-1">
                <Badge tone="stone">{KIND_LABELS[b.kind] ?? b.kind}</Badge>
                <Badge tone={b.status === 'SUCCESS' ? 'green' : 'red'}>
                  {b.status === 'SUCCESS' ? 'Réussie' : 'Échouée'}
                </Badge>
                {b.encrypted && <Badge tone="blue">Chiffrée</Badge>}
              </span>
            </div>
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              {formatDateTime(b.created_at)} · {formatSize(b.size_bytes)} ·{' '}
              {b.dialect}
              {b.verified_at && ` · vérifiée le ${formatDateTime(b.verified_at)}`}
              {b.restored_at && ` · restaurée le ${formatDateTime(b.restored_at)}`}
            </p>
            {b.error && <p className="mt-1 text-sm text-red-600">{b.error}</p>}
            {b.status === 'SUCCESS' && (
              <div className="mt-2 flex flex-wrap gap-2">
                {canManage && b.filename && (
                  <Button variant="secondary"
                    onClick={() => downloadBackup(b.id, b.filename!)}>
                    Télécharger
                  </Button>
                )}
                {canManage && (
                  <Button variant="secondary" disabled={verifyMut.isPending}
                    onClick={() => verifyMut.mutate(b.id)}>
                    Vérifier l'intégrité
                  </Button>
                )}
                {canRestore && (
                  <Button variant="danger"
                    onClick={() => { setRestoreTarget(b); setConfirmation(''); }}>
                    Restaurer…
                  </Button>
                )}
                {canManage && (
                  <Button variant="ghost" disabled={deleteMut.isPending}
                    onClick={() => deleteMut.mutate(b.id)}>
                    Supprimer
                  </Button>
                )}
              </div>
            )}
          </Card>
        ))}
      </div>

      {restoreTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md">
            <h2 className="mb-2 text-lg font-bold">Restaurer cette sauvegarde ?</h2>
            <p className="text-sm">
              La base actuelle sera remplacée par{' '}
              <strong className="break-all">{restoreTarget.filename}</strong>.
              Une copie de sécurité vérifiée de la base actuelle sera créée
              avant, et la restauration sera annulée automatiquement en cas
              d'échec.
            </p>
            <div className="mt-3">
              <Label>Tapez RESTAURER pour confirmer</Label>
              <Input value={confirmation}
                onChange={(e) => setConfirmation(e.target.value)}
                placeholder="RESTAURER" autoFocus />
            </div>
            {restoreMut.isError && <ErrorState error={restoreMut.error} />}
            <div className="mt-4 flex justify-end gap-2">
              <Button variant="secondary"
                onClick={() => setRestoreTarget(null)}>
                Annuler
              </Button>
              <Button variant="danger"
                disabled={confirmation.trim().toUpperCase() !== 'RESTAURER'
                  || restoreMut.isPending}
                onClick={() => restoreMut.mutate()}>
                {restoreMut.isPending ? 'Restauration…' : 'Restaurer'}
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
