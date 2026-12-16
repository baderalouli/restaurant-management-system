import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Employee, Shift } from '../api/types';
import { useAuth } from '../stores/auth';
import { SHIFT_STATUS_LABELS, formatDate, formatDateTime, formatMAD } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';

interface EmployeeForm {
  id: number | null; full_name: string; phone: string; email: string; position: string;
  hire_date: string; base_salary: string; create_account: boolean;
  username: string; password: string; roles: string;
}
const EMPTY_EMPLOYEE: EmployeeForm = {
  id: null, full_name: '', phone: '', email: '', position: '', hire_date: '',
  base_salary: '', create_account: false, username: '', password: '', roles: '',
};

interface ShiftForm { employee_id: string; starts_at: string; ends_at: string; role_label: string; notes: string }
const EMPTY_SHIFT: ShiftForm = { employee_id: '', starts_at: '', ends_at: '', role_label: '', notes: '' };

function parseRoles(text: string): string[] {
  return text.split(',').map((r) => r.trim()).filter(Boolean);
}

function workedText(minutes: number | null): string {
  if (minutes === null || minutes === undefined) return 'En cours';
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h > 0 ? `${h} h ${String(m).padStart(2, '0')}` : `${m} min`;
}

export default function Employes() {
  const queryClient = useQueryClient();
  const canManageUsers = useAuth((s) => s.hasPermission)('users.manage');
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<EmployeeForm | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<Employee | null>(null);
  const [rolesForm, setRolesForm] = useState<{ employee: Employee; roles: string } | null>(null);
  const [employeeFilter, setEmployeeFilter] = useState('');
  const [shiftForm, setShiftForm] = useState<ShiftForm | null>(null);

  const employeesQ = useQuery({ queryKey: ['employees'], queryFn: api.employees });
  const filterId = employeeFilter === '' ? undefined : Number(employeeFilter);
  const shiftsQ = useQuery({
    queryKey: ['shifts', employeeFilter],
    queryFn: () => api.shifts(filterId),
  });
  const attendanceQ = useQuery({
    queryKey: ['attendance', employeeFilter],
    queryFn: () => api.attendance(filterId),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['employees'] });
    queryClient.invalidateQueries({ queryKey: ['shifts'] });
    queryClient.invalidateQueries({ queryKey: ['attendance'] });
    queryClient.invalidateQueries({ queryKey: ['delivery-drivers'] });
  };
  const onError = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');
  const onOk = () => { setError(null); invalidate(); };

  const saveMut = useMutation({
    mutationFn: (f: EmployeeForm) => {
      const base = {
        full_name: f.full_name.trim(), phone: f.phone.trim() || null, email: f.email.trim() || null,
        position: f.position.trim() || null, hire_date: f.hire_date || null,
        base_salary: f.base_salary === '' ? null : Number(f.base_salary),
      };
      if (f.id !== null) return api.updateEmployee(f.id, base);
      return api.createEmployee({
        ...base,
        ...(f.create_account
          ? { username: f.username.trim(), password: f.password, roles: parseRoles(f.roles) }
          : {}),
      });
    },
    onSuccess: () => { setForm(null); onOk(); },
    onError,
  });
  const deleteMut = useMutation({
    mutationFn: (e: Employee) => api.deleteEmployee(e.id),
    onSuccess: () => { setConfirmDelete(null); onOk(); },
    onError,
  });
  const rolesMut = useMutation({
    mutationFn: (v: { employee: Employee; roles: string }) =>
      api.setEmployeeRoles(v.employee.id, parseRoles(v.roles)),
    onSuccess: () => { setRolesForm(null); onOk(); },
    onError,
  });
  const createShiftMut = useMutation({
    mutationFn: (f: ShiftForm) => api.createShift({
      employee_id: Number(f.employee_id),
      starts_at: new Date(f.starts_at).toISOString(),
      ends_at: new Date(f.ends_at).toISOString(),
      ...(f.role_label.trim() ? { role_label: f.role_label.trim() } : {}),
      ...(f.notes.trim() ? { notes: f.notes.trim() } : {}),
    }),
    onSuccess: () => { setShiftForm(null); onOk(); },
    onError,
  });
  const cancelShiftMut = useMutation({
    mutationFn: (s: Shift) => api.cancelShift(s.id),
    onSuccess: onOk,
    onError,
  });
  const clockInMut = useMutation({
    mutationFn: (employeeId: number) => api.clockIn(employeeId),
    onSuccess: onOk,
    onError,
  });
  const clockOutMut = useMutation({
    mutationFn: (employeeId: number) => api.clockOut(employeeId),
    onSuccess: onOk,
    onError,
  });

  function onSubmit(e: FormEvent) { e.preventDefault(); if (form) saveMut.mutate(form); }
  function onShiftSubmit(e: FormEvent) { e.preventDefault(); if (shiftForm) createShiftMut.mutate(shiftForm); }
  function startEdit(emp: Employee) {
    setForm({
      ...EMPTY_EMPLOYEE, id: emp.id, full_name: emp.full_name, phone: emp.phone ?? '',
      email: emp.email ?? '', position: emp.position ?? '',
      hire_date: emp.hire_date ? emp.hire_date.slice(0, 10) : '',
      base_salary: emp.base_salary === null ? '' : String(emp.base_salary),
      username: emp.username ?? '', roles: emp.roles.join(', '),
    });
  }

  const employees = employeesQ.data ?? [];
  const accountInvalid = Boolean(form && form.id === null && form.create_account
    && (form.username.trim() === '' || form.password === ''));

  return (
    <div>
      <PageTitle>Employés</PageTitle>
      {error && <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      {!form && (
        <Button className="mb-4" onClick={() => setForm({ ...EMPTY_EMPLOYEE })}>Nouvel employé</Button>
      )}

      {form && (
        <Card className="mb-4">
          <h2 className="mb-3 text-lg font-bold">{form.id === null ? 'Nouvel employé' : 'Modifier l\'employé'}</h2>
          <form onSubmit={onSubmit} className="grid gap-3 md:grid-cols-3">
            <div><Label>Nom complet *</Label>
              <Input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></div>
            <div><Label>Téléphone</Label>
              <Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
            <div><Label>E-mail</Label>
              <Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            <div><Label>Poste</Label>
              <Input value={form.position} onChange={(e) => setForm({ ...form, position: e.target.value })}
                     placeholder="Ex. Serveur, Cuisinier, Livreur" /></div>
            <div><Label>Date d'embauche</Label>
              <Input type="date" value={form.hire_date} onChange={(e) => setForm({ ...form, hire_date: e.target.value })} /></div>
            <div><Label>Salaire de base (MAD)</Label>
              <Input type="number" min="0" step="0.01" value={form.base_salary}
                     onChange={(e) => setForm({ ...form, base_salary: e.target.value })} /></div>

            {form.id === null && (
              <div className="md:col-span-3">
                <label className="flex items-center gap-2 text-sm font-medium">
                  <input type="checkbox" checked={form.create_account}
                         onChange={(e) => setForm({ ...form, create_account: e.target.checked })} />
                  Créer aussi un compte de connexion pour cet employé
                </label>
                {form.create_account && (
                  <div className="mt-3 grid gap-3 md:grid-cols-3">
                    <div><Label>Nom d'utilisateur *</Label>
                      <Input required value={form.username}
                             onChange={(e) => setForm({ ...form, username: e.target.value })} /></div>
                    <div><Label>Mot de passe *</Label>
                      <Input type="password" required value={form.password} autoComplete="new-password"
                             onChange={(e) => setForm({ ...form, password: e.target.value })} /></div>
                    {canManageUsers && (
                      <div><Label>Rôles (séparés par des virgules)</Label>
                        <Input value={form.roles} onChange={(e) => setForm({ ...form, roles: e.target.value })}
                               placeholder="Ex. waiter, cashier" /></div>
                    )}
                  </div>
                )}
              </div>
            )}

            <div className="flex gap-2">
              <Button type="submit" disabled={saveMut.isPending || form.full_name.trim() === '' || accountInvalid}>
                {saveMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
              </Button>
              <Button type="button" variant="secondary" onClick={() => setForm(null)}>Annuler</Button>
            </div>
          </form>
        </Card>
      )}

      {confirmDelete && (
        <Card className="mb-4 border-red-300 dark:border-red-900">
          <p className="text-sm">Supprimer l'employé <strong>{confirmDelete.full_name}</strong> ?</p>
          <div className="mt-3 flex gap-2">
            <Button variant="danger" disabled={deleteMut.isPending} onClick={() => deleteMut.mutate(confirmDelete)}>
              Confirmer la suppression
            </Button>
            <Button variant="secondary" onClick={() => setConfirmDelete(null)}>Retour</Button>
          </div>
        </Card>
      )}

      {rolesForm && canManageUsers && (
        <Card className="mb-4">
          <h2 className="mb-2 text-lg font-bold">Rôles de {rolesForm.employee.full_name}</h2>
          <p className="mb-3 text-sm text-slate-500 dark:text-slate-400">
            Rôles actuels : {rolesForm.employee.roles.length > 0 ? rolesForm.employee.roles.join(', ') : 'aucun'}.
            Saisissez la nouvelle liste, séparée par des virgules (vide = aucun rôle).
          </p>
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-64 flex-1">
              <Label>Rôles</Label>
              <Input value={rolesForm.roles}
                     onChange={(e) => setRolesForm({ ...rolesForm, roles: e.target.value })}
                     placeholder="Ex. waiter, cashier" />
            </div>
            <Button disabled={rolesMut.isPending} onClick={() => rolesMut.mutate(rolesForm)}>
              {rolesMut.isPending ? 'Enregistrement…' : 'Enregistrer les rôles'}
            </Button>
            <Button variant="secondary" onClick={() => setRolesForm(null)}>Annuler</Button>
          </div>
        </Card>
      )}

      {employeesQ.isPending && <Spinner />}
      {employeesQ.isError && <ErrorState error={employeesQ.error} onRetry={() => employeesQ.refetch()} />}
      {employeesQ.data && employees.length === 0 && <EmptyState text="Aucun employé enregistré." />}
      {employees.length > 0 && (
        <Card className="mb-6 overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left dark:border-slate-800">
                <th className="p-3">Employé</th><th className="p-3">Poste</th><th className="p-3">Embauche</th>
                <th className="p-3">Salaire de base</th><th className="p-3">Compte / rôles</th><th className="p-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {employees.map((emp) => (
                <tr key={emp.id} className="border-b border-slate-100 align-top last:border-0 dark:border-slate-800">
                  <td className="p-3 font-medium">{emp.full_name}
                    {!emp.is_active && <> <Badge tone="red">Inactif</Badge></>}
                    <span className="block text-xs font-normal text-slate-500 dark:text-slate-400">
                      {[emp.phone, emp.email].filter(Boolean).join(' · ') || '—'}
                    </span></td>
                  <td className="p-3">{emp.position ?? '—'}</td>
                  <td className="p-3">{formatDate(emp.hire_date)}</td>
                  <td className="p-3">{formatMAD(emp.base_salary)}</td>
                  <td className="p-3">
                    {emp.username ? <span className="block">{emp.username}</span> : <span className="block text-slate-500">Sans compte</span>}
                    <span className="flex flex-wrap gap-1">
                      {emp.roles.map((r) => <Badge key={r} tone="blue">{r}</Badge>)}
                    </span></td>
                  <td className="p-3">
                    <div className="flex flex-wrap gap-1">
                      <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => startEdit(emp)}>Modifier</Button>
                      {canManageUsers && (
                        <Button variant="secondary" className="px-2 py-1 text-xs"
                                onClick={() => setRolesForm({ employee: emp, roles: emp.roles.join(', ') })}>
                          Rôles
                        </Button>
                      )}
                      <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setConfirmDelete(emp)}>Supprimer</Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div>
          <Label>Employé (planning et pointage)</Label>
          <Select value={employeeFilter} onChange={(e) => setEmployeeFilter(e.target.value)} className="w-64">
            <option value="">Tous les employés</option>
            {employees.map((emp) => (
              <option key={emp.id} value={emp.id}>{emp.full_name}</option>
            ))}
          </Select>
        </div>
        <Button variant="secondary" onClick={() => { shiftsQ.refetch(); attendanceQ.refetch(); }}>Actualiser</Button>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <section>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-bold">Planning (shifts)</h2>
            {!shiftForm && (
              <Button variant="secondary"
                      onClick={() => setShiftForm({ ...EMPTY_SHIFT, employee_id: employeeFilter })}>
                Nouveau shift
              </Button>
            )}
          </div>

          {shiftForm && (
            <Card className="mb-4">
              <form onSubmit={onShiftSubmit} className="grid gap-3 sm:grid-cols-2">
                <div><Label>Employé *</Label>
                  <Select required className="w-full" value={shiftForm.employee_id}
                          onChange={(e) => setShiftForm({ ...shiftForm, employee_id: e.target.value })}>
                    <option value="">Choisir un employé…</option>
                    {employees.map((emp) => (
                      <option key={emp.id} value={emp.id}>{emp.full_name}</option>
                    ))}
                  </Select></div>
                <div><Label>Rôle / poste du shift</Label>
                  <Input value={shiftForm.role_label}
                         onChange={(e) => setShiftForm({ ...shiftForm, role_label: e.target.value })}
                         placeholder="Ex. Service du soir" /></div>
                <div><Label>Début *</Label>
                  <Input type="datetime-local" required value={shiftForm.starts_at}
                         onChange={(e) => setShiftForm({ ...shiftForm, starts_at: e.target.value })} /></div>
                <div><Label>Fin *</Label>
                  <Input type="datetime-local" required value={shiftForm.ends_at}
                         onChange={(e) => setShiftForm({ ...shiftForm, ends_at: e.target.value })} /></div>
                <div className="sm:col-span-2"><Label>Notes</Label>
                  <Input value={shiftForm.notes}
                         onChange={(e) => setShiftForm({ ...shiftForm, notes: e.target.value })} /></div>
                <div className="flex gap-2">
                  <Button type="submit"
                          disabled={createShiftMut.isPending || shiftForm.employee_id === ''
                            || shiftForm.starts_at === '' || shiftForm.ends_at === ''
                            || new Date(shiftForm.ends_at) <= new Date(shiftForm.starts_at)}>
                    {createShiftMut.isPending ? 'Création…' : 'Créer le shift'}
                  </Button>
                  <Button type="button" variant="secondary" onClick={() => setShiftForm(null)}>Annuler</Button>
                </div>
              </form>
            </Card>
          )}

          {shiftsQ.isPending && <Spinner />}
          {shiftsQ.isError && <ErrorState error={shiftsQ.error} onRetry={() => shiftsQ.refetch()} />}
          {shiftsQ.data && shiftsQ.data.length === 0 && <EmptyState text="Aucun shift planifié." />}
          {shiftsQ.data && shiftsQ.data.length > 0 && (
            <Card className="overflow-x-auto p-0">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-left dark:border-slate-800">
                    <th className="p-3">Employé</th><th className="p-3">Début</th><th className="p-3">Fin</th>
                    <th className="p-3">Statut</th><th className="p-3">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {shiftsQ.data.map((s) => (
                    <tr key={s.id} className="border-b border-slate-100 align-top last:border-0 dark:border-slate-800">
                      <td className="p-3 font-medium">{s.employee_name ?? `Employé n°${s.employee_id}`}
                        {s.role_label && <span className="block text-xs font-normal text-slate-500 dark:text-slate-400">{s.role_label}</span>}
                        {s.notes && <span className="block text-xs font-normal text-slate-500 dark:text-slate-400">{s.notes}</span>}</td>
                      <td className="p-3">{formatDateTime(s.starts_at)}</td>
                      <td className="p-3">{formatDateTime(s.ends_at)}</td>
                      <td className="p-3">
                        <Badge tone={s.status === 'CANCELLED' ? 'red' : s.status === 'COMPLETED' ? 'green' : 'blue'}>
                          {SHIFT_STATUS_LABELS[s.status] ?? s.status}
                        </Badge>
                      </td>
                      <td className="p-3">
                        {s.status !== 'CANCELLED' && s.status !== 'COMPLETED' ? (
                          <Button variant="danger" className="px-2 py-1 text-xs" disabled={cancelShiftMut.isPending}
                                  onClick={() => cancelShiftMut.mutate(s)}>
                            Annuler
                          </Button>
                        ) : <span className="text-xs text-slate-500">—</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </section>

        <section>
          <h2 className="mb-3 text-lg font-bold">Pointage (présence)</h2>
          <Card className="mb-4">
            {employeeFilter === '' ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Sélectionnez un employé ci-dessus pour pointer son entrée ou sa sortie.
              </p>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <Button disabled={clockInMut.isPending}
                        onClick={() => clockInMut.mutate(Number(employeeFilter))}>
                  {clockInMut.isPending ? 'Pointage…' : 'Pointer l\'entrée'}
                </Button>
                <Button variant="secondary" disabled={clockOutMut.isPending}
                        onClick={() => clockOutMut.mutate(Number(employeeFilter))}>
                  {clockOutMut.isPending ? 'Pointage…' : 'Pointer la sortie'}
                </Button>
              </div>
            )}
          </Card>

          {attendanceQ.isPending && <Spinner />}
          {attendanceQ.isError && <ErrorState error={attendanceQ.error} onRetry={() => attendanceQ.refetch()} />}
          {attendanceQ.data && attendanceQ.data.length === 0 && <EmptyState text="Aucun pointage enregistré." />}
          {attendanceQ.data && attendanceQ.data.length > 0 && (
            <Card className="overflow-x-auto p-0">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-left dark:border-slate-800">
                    <th className="p-3">Employé</th><th className="p-3">Entrée</th><th className="p-3">Sortie</th>
                    <th className="p-3">Temps travaillé</th>
                  </tr>
                </thead>
                <tbody>
                  {attendanceQ.data.map((a) => (
                    <tr key={a.id} className="border-b border-slate-100 align-top last:border-0 dark:border-slate-800">
                      <td className="p-3 font-medium">{a.employee_name ?? `Employé n°${a.employee_id}`}
                        {a.notes && <span className="block text-xs font-normal text-slate-500 dark:text-slate-400">{a.notes}</span>}</td>
                      <td className="p-3">{formatDateTime(a.clock_in)}</td>
                      <td className="p-3">{a.clock_out ? formatDateTime(a.clock_out) : <Badge tone="green">Présent</Badge>}</td>
                      <td className="p-3">{workedText(a.worked_minutes)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </section>
      </div>
    </div>
  );
}
