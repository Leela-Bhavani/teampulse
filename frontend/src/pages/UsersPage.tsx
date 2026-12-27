import { useState } from 'react';
import { Plus, UserMinus, UserPlus } from 'lucide-react';
import { Avatar, Badge, Button, Card, ConfirmDialog, EmptyState, ErrorState, Field, Input, LoadingState, Modal, Select, Table, Td, Th } from '@/components/ui';
import { PageHeader, StatCard } from '@/components/common';
import { ROLE_LABEL } from '@/utils/constants';
import { formatDate } from '@/utils/format';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { usersApi } from '@/services';
import { ApiError } from '@/services/api';
import type { Role } from '@/types';

const ROLE_MATRIX: { capability: string; allowed: boolean[] }[] = [
  { capability: 'Manage users & roles', allowed: [true, false, false, false] },
  { capability: 'Create projects', allowed: [true, true, false, false] },
  { capability: 'Edit own projects', allowed: [true, true, false, false] },
  { capability: 'Create & assign teams', allowed: [true, true, false, false] },
  { capability: 'Create & edit tasks', allowed: [true, true, true, false] },
  { capability: 'Update own task status', allowed: [true, true, true, true] },
  { capability: 'Delete tasks', allowed: [true, true, true, false] },
  { capability: 'Report blockers', allowed: [true, true, true, true] },
  { capability: 'Organization analytics', allowed: [true, true, false, false] },
];

export default function UsersPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [role, setRole] = useState<'' | Role>('');
  const [search, setSearch] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [deactivating, setDeactivating] = useState<{ id: string; name: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ full_name: '', email: '', password: '', role: 'DEVELOPER', job_title: '' });

  const users = useQuery(
    (signal) => usersApi.list({ page_size: 200, role: role || undefined, q: search || undefined }),
    [role, search],
  );

  const createUser = async () => {
    setBusy(true);
    try {
      await usersApi.create({ ...form, job_title: form.job_title || null });
      toast.success('User created', form.full_name);
      setCreateOpen(false);
      setForm({ full_name: '', email: '', password: '', role: 'DEVELOPER', job_title: '' });
      await users.refetch();
    } catch (error) {
      toast.error('Could not create user', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const deactivate = async () => {
    if (!deactivating) return;
    setBusy(true);
    try {
      await usersApi.deactivate(deactivating.id);
      toast.success('User deactivated', deactivating.name);
      setDeactivating(null);
      await users.refetch();
    } catch (error) {
      toast.error('Could not deactivate user', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const toggleRole = async (id: string, nextRole: Role) => {
    try {
      await usersApi.update(id, { role: nextRole });
      toast.success('Role updated');
      await users.refetch();
    } catch (error) {
      toast.error('Could not update role', (error as ApiError).message);
    }
  };

  const items = users.data?.items ?? [];

  return (
    <div className="space-y-4">
      <PageHeader
        title="People"
        description="Administrator-only user management: roles, activation and access."
        actions={
          <Button icon={<UserPlus className="h-4 w-4" />} onClick={() => setCreateOpen(true)}>
            Add user
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Total people" value={items.length} tone="neutral" />
        <StatCard label="Managers" value={items.filter((item) => item.role === 'PROJECT_MANAGER').length} />
        <StatCard label="Team leaders" value={items.filter((item) => item.role === 'TEAM_LEADER').length} tone="warning" />
        <StatCard label="Developers" value={items.filter((item) => item.role === 'DEVELOPER').length} tone="success" />
      </div>

      <Card className="p-3">
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input placeholder="Search name or email…" value={search} onChange={(event) => setSearch(event.target.value)} aria-label="Search people" className="flex-1" />
          <Select value={role} onChange={(event) => setRole(event.target.value as Role | '')} aria-label="Filter by role" className="sm:w-48">
            <option value="">All roles</option>
            {(Object.keys(ROLE_LABEL) as Role[]).map((item) => (
              <option key={item} value={item}>
                {ROLE_LABEL[item]}
              </option>
            ))}
          </Select>
        </div>
      </Card>

      <Card>
        {users.loading && !users.data ? (
          <LoadingState label="Loading people…" rows={5} />
        ) : users.error ? (
          <ErrorState message={users.error.message} onRetry={() => void users.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState icon={<UserPlus className="h-5 w-5" />} title="No users found" description="Adjust the filters or add a new team member." />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Name</Th>
                <Th>Email</Th>
                <Th>Role</Th>
                <Th>Status</Th>
                <Th>Joined</Th>
                <Th>Actions</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((person) => (
                <tr key={person.id}>
                  <Td>
                    <div className="flex items-center gap-2">
                      <Avatar name={person.full_name} color={person.avatar_color} size="sm" />
                      <div>
                        <p className="text-xs font-medium text-slate-800 dark:text-slate-100">{person.full_name}</p>
                        <p className="text-[10px] text-slate-400">{person.job_title ?? '—'}</p>
                      </div>
                    </div>
                  </Td>
                  <Td>
                    <span className="text-xs text-slate-600 dark:text-slate-300">{person.email}</span>
                  </Td>
                  <Td>
                    <Select
                      value={person.role}
                      onChange={(event) => void toggleRole(person.id, event.target.value as Role)}
                      className="h-8 w-40 text-xs"
                      aria-label={`Role for ${person.full_name}`}
                      disabled={person.id === user?.id}
                    >
                      {(Object.keys(ROLE_LABEL) as Role[]).map((item) => (
                        <option key={item} value={item}>
                          {ROLE_LABEL[item]}
                        </option>
                      ))}
                    </Select>
                  </Td>
                  <Td>{person.is_active ? <Badge tone="success">Active</Badge> : <Badge tone="danger">Inactive</Badge>}</Td>
                  <Td>
                    <span className="text-xs text-slate-500 dark:text-slate-400">{formatDate(person.created_at)}</span>
                  </Td>
                  <Td>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/40"
                      disabled={!person.is_active || person.id === user?.id}
                      onClick={() => setDeactivating({ id: person.id, name: person.full_name })}
                      icon={<UserMinus className="h-3.5 w-3.5" />}
                    >
                      Deactivate
                    </Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Add a user"
        description="New users are created inside your organization with the selected role."
        footer={
          <>
            <Button variant="secondary" onClick={() => setCreateOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button onClick={() => void createUser()} loading={busy} icon={<Plus className="h-4 w-4" />}>
              Create user
            </Button>
          </>
        }
      >
        <div className="space-y-3.5">
          <Field label="Full name" required htmlFor="user-name">
            <Input id="user-name" value={form.full_name} onChange={(event) => setForm((f) => ({ ...f, full_name: event.target.value }))} />
          </Field>
          <Field label="Email" required htmlFor="user-email">
            <Input id="user-email" type="email" value={form.email} onChange={(event) => setForm((f) => ({ ...f, email: event.target.value }))} />
          </Field>
          <Field label="Temporary password" required hint="At least 8 characters with a letter and a digit" htmlFor="user-password">
            <Input id="user-password" type="password" value={form.password} onChange={(event) => setForm((f) => ({ ...f, password: event.target.value }))} />
          </Field>
          <div className="grid gap-3.5 sm:grid-cols-2">
            <Field label="Role" htmlFor="user-role">
              <Select id="user-role" value={form.role} onChange={(event) => setForm((f) => ({ ...f, role: event.target.value }))}>
                {(Object.keys(ROLE_LABEL) as Role[]).map((item) => (
                  <option key={item} value={item}>
                    {ROLE_LABEL[item]}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Job title" htmlFor="user-title">
              <Input id="user-title" value={form.job_title} onChange={(event) => setForm((f) => ({ ...f, job_title: event.target.value }))} />
            </Field>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(deactivating)}
        title={`Deactivate ${deactivating?.name ?? 'user'}?`}
        description="The user will no longer be able to sign in. Existing task assignments are preserved for history."
        confirmLabel="Deactivate"
        onConfirm={() => void deactivate()}
        onCancel={() => setDeactivating(null)}
        loading={busy}
      />

      <section className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Role reference</h2>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Permissions are enforced by the API on every request — these are not frontend-only hints.
        </p>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
                <th className="pb-2 pr-4 font-medium">Capability</th>
                {(Object.keys(ROLE_LABEL) as Role[]).map((role) => (
                  <th key={role} className="pb-2 pr-4 font-medium last:pr-0">
                    {ROLE_LABEL[role]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="text-slate-600 dark:text-slate-300">
              {ROLE_MATRIX.map((row) => (
                <tr key={row.capability} className="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                  <td className="py-2 pr-4 text-slate-700 dark:text-slate-200">{row.capability}</td>
                  {row.allowed.map((flag, index) => (
                    <td key={index} className="py-2 pr-4 last:pr-0">
                      {flag ? (
                        <span className="text-emerald-600 dark:text-emerald-400">Allowed</span>
                      ) : (
                        <span className="text-slate-400 dark:text-slate-600">—</span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <p className="text-[11px] text-slate-400 dark:text-slate-500">
        Admins manage users and all projects · Managers own projects and teams · Team leaders plan their team's work · Developers update their own tasks.
      </p>
    </div>
  );
}
