import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import QRCode from 'qrcode';
import { api } from '../api/client';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Spinner } from '../components/ui';
import { useAuth } from '../stores/auth';

interface IssuedQr { label: string; url: string; dataUrl: string }

function absoluteMenuUrl(menuUrl: string, baseUrl: string): string {
  if (menuUrl.startsWith('http')) return menuUrl;
  if (baseUrl) return `${baseUrl.replace(/\/$/, '')}${menuUrl}`;
  return `${window.location.origin}${window.location.pathname}${menuUrl}`;
}

export default function QrAdmin() {
  const qc = useQueryClient();
  const canManage = useAuth((s) => s.hasPermission)('qr.manage');
  const [error, setError] = useState<string | null>(null);
  const [issued, setIssued] = useState<IssuedQr | null>(null);
  const [baseUrl, setBaseUrl] = useState('');

  const tablesQ = useQuery({ queryKey: ['qr-tables'], queryFn: api.qrTables });
  const settings = tablesQ.data?.settings;
  useEffect(() => { if (settings) setBaseUrl(settings.qr_public_base_url); }, [settings?.qr_public_base_url]);

  const invalidate = () => qc.invalidateQueries({ queryKey: ['qr-tables'] });
  const onErr = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');

  async function showQr(label: string, menuUrl: string) {
    const url = absoluteMenuUrl(menuUrl, baseUrl);
    const dataUrl = await QRCode.toDataURL(url, { width: 640, margin: 2 });
    setIssued({ label, url, dataUrl });
  }

  const settingsMut = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.updateQrSettings(payload),
    onSuccess: () => { setError(null); invalidate(); },
    onError: onErr,
  });
  const regenMut = useMutation({
    mutationFn: (tableId: number) => api.regenerateQr(tableId),
    onSuccess: async (r) => { setError(null); invalidate(); await showQr(`Table ${r.table_name}`, r.menu_url); },
    onError: onErr,
  });
  const deactivateMut = useMutation({
    mutationFn: (tableId: number) => api.deactivateQr(tableId),
    onSuccess: () => { setError(null); setIssued(null); invalidate(); },
    onError: onErr,
  });
  const takeawayMut = useMutation({
    mutationFn: () => api.regenerateTakeawayQr(),
    onSuccess: async (r) => { setError(null); invalidate(); await showQr('À emporter', r.menu_url); },
    onError: onErr,
  });

  return (
    <div>
      <PageTitle>Commande par QR code</PageTitle>
      {error && <p className="mb-3 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      {settings && (
        <Card className="mb-4">
          <h2 className="mb-3 font-semibold">Réglages</h2>
          <div className="space-y-2 text-sm">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={settings.qr_ordering_enabled} disabled={!canManage}
                onChange={(e) => settingsMut.mutate({ qr_ordering_enabled: e.target.checked })} />
              Commande QR activée
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={settings.qr_requires_staff_confirmation} disabled={!canManage}
                onChange={(e) => settingsMut.mutate({ qr_requires_staff_confirmation: e.target.checked })} />
              Confirmation du personnel requise avant envoi en cuisine
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={settings.qr_takeaway_enabled} disabled={!canManage}
                onChange={(e) => settingsMut.mutate({ qr_takeaway_enabled: e.target.checked })} />
              QR « à emporter » / menu activé
            </label>
            <div className="max-w-md pt-1">
              <Label>URL publique de base (ex. http://192.168.1.5:5173 sur le Wi-Fi du restaurant) — vide = cette adresse</Label>
              {!baseUrl && ['127.0.0.1', 'localhost'].includes(window.location.hostname) && (
                <p className="mb-2 rounded-xl bg-amber-50 p-2 text-xs text-amber-800 dark:bg-amber-950 dark:text-amber-200">
                  Attention : vous êtes sur {window.location.hostname}. Un QR généré avec cette
                  adresse ne marchera pas sur le téléphone du client (127.0.0.1 = le téléphone
                  lui-même). Renseignez l'adresse IP locale du PC sur le Wi-Fi
                  (ex. http://192.168.1.5:5173), enregistrez, puis régénérez le QR.
                  Le téléphone doit être sur le même Wi-Fi.
                </p>
              )}
              <div className="flex gap-2">
                <Input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} disabled={!canManage} />
                {canManage && (
                  <Button variant="secondary" onClick={() => settingsMut.mutate({ qr_public_base_url: baseUrl.trim() })}>
                    Enregistrer
                  </Button>
                )}
              </div>
            </div>
          </div>
        </Card>
      )}

      {issued && (
        <Card className="mb-4 text-center">
          <h2 className="font-semibold">QR code — {issued.label}</h2>
          <img src={issued.dataUrl} alt={`QR code ${issued.label}`} className="mx-auto my-3 h-64 w-64" />
          <p className="break-all text-xs text-slate-500">{issued.url}</p>
          <p className="mt-1 text-xs text-amber-700 dark:text-amber-300">
            Ce code n'est affiché qu'une fois : téléchargez-le ou imprimez-le maintenant.
            Régénérer invalide l'ancien code.
          </p>
          <div className="mt-3 flex justify-center gap-2">
            <a href={issued.dataUrl} download={`qr-${issued.label.replace(/\s+/g, '-').toLowerCase()}.png`}
              className="rounded-xl bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700">
              Télécharger PNG
            </a>
            <Button variant="secondary" onClick={() => window.print()}>Imprimer</Button>
            <Button variant="secondary" onClick={() => setIssued(null)}>Fermer</Button>
          </div>
        </Card>
      )}

      {tablesQ.isPending && <Spinner />}
      {tablesQ.isError && <ErrorState error={tablesQ.error} onRetry={() => tablesQ.refetch()} />}
      {tablesQ.data && tablesQ.data.tables.length === 0 && <EmptyState text="Aucune table. Créez d'abord le plan de salle." />}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {(tablesQ.data?.tables ?? []).map((t) => (
          <Card key={t.table_id}>
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-semibold">Table {t.table_name}{t.area_name ? ` · ${t.area_name}` : ''}</h3>
              {t.has_token && t.is_active
                ? <Badge tone="green">QR actif</Badge>
                : <Badge tone="stone">Pas de QR actif</Badge>}
            </div>
            {canManage && (
              <div className="mt-3 flex flex-wrap gap-2">
                <Button onClick={() => regenMut.mutate(t.table_id)} disabled={regenMut.isPending}>
                  {t.has_token ? 'Régénérer le QR' : 'Générer le QR'}
                </Button>
                {t.has_token && t.is_active && (
                  <Button variant="danger" onClick={() => deactivateMut.mutate(t.table_id)}>Désactiver</Button>
                )}
              </div>
            )}
          </Card>
        ))}
        <Card>
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-semibold">QR à emporter / menu</h3>
            <Badge tone={settings?.qr_takeaway_enabled ? 'green' : 'stone'}>
              {settings?.qr_takeaway_enabled ? 'Activé' : 'Désactivé'}
            </Badge>
          </div>
          {canManage && (
            <div className="mt-3 flex flex-wrap gap-2">
              <Button onClick={() => takeawayMut.mutate()} disabled={takeawayMut.isPending}>
                Générer / régénérer
              </Button>
              <Button variant="danger" onClick={() => api.deactivateTakeawayQr().then(invalidate).catch(onErr)}>
                Désactiver
              </Button>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
