import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { formatDateTime } from '../lib/format';
import { Card, EmptyState, ErrorState, PageTitle, Spinner } from '../components/ui';

const PREFERRED = ['id', 'created_at', 'timestamp', 'user_id', 'username', 'action', 'entity', 'entity_type', 'entity_id', 'details', 'description'];

export default function Audit() {
  const q = useQuery({ queryKey: ['audit'], queryFn: api.audit });

  const columns = q.data && q.data.length > 0
    ? [...PREFERRED.filter((c) => c in q.data[0]), ...Object.keys(q.data[0]).filter((c) => !PREFERRED.includes(c))]
    : [];

  const cell = (key: string, value: unknown) => {
    if (value === null || value === undefined) return '—';
    if (key.includes('at') || key === 'timestamp') return formatDateTime(String(value));
    if (typeof value === 'object') return JSON.stringify(value);
    return String(value);
  };

  return (
    <div>
      <PageTitle>Journal d'audit</PageTitle>
      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && q.data.length === 0 && <EmptyState text="Aucune entrée d'audit." />}
      {q.data && q.data.length > 0 && (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left dark:border-slate-800">
                {columns.map((c) => <th key={c} className="p-3">{c}</th>)}
              </tr>
            </thead>
            <tbody>
              {q.data.map((row, i) => (
                <tr key={row.id ?? i} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                  {columns.map((c) => <td key={c} className="max-w-xs truncate p-3" title={cell(c, row[c])}>{cell(c, row[c])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
