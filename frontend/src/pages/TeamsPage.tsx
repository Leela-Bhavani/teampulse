import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Users } from 'lucide-react';
import { Avatar, Badge, Button, Card, EmptyState, ErrorState, Field, Input, LoadingState, Modal, ProgressBar, Select, Tabs, Textarea } from '@/components/ui';
import { PageHeader } from '@/components/common';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { projectsApi, teamsApi, usersApi } from '@/services';
import { ApiError } from '@/services/api';
import { formatDate } from '@/utils/format';
import { canCreateProject } from '@/utils/permissions';
import type { User } from '@/types';

export default function TeamsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [scope, setScope] = useState<'all' | 'mine'>('all');
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({ project_id: '', name: '', description: '', leader_id: '', member_ids: [] as string[] });
  const [busy, setBusy] = useState(false);

  const teams = useQuery((signal) => teamsApi.list(scope === 'mine' ? { mine: true } : {}), [scope]);
  const projects = useQuery((signal) => projectsApi.list({ page_size: 100 }), []);
  const people = useQuery((signal) => usersApi.list({ page_size: 200 }), []);

  const projectsById = useMemo(() => {
    const map = new Map<string, string>();
    projects.data?.items.forEach((project) => map.set(project.id, `${project.key} · ${project.name}`));
    return map;
  }, [projects.data]);

  const createTeam = async () => {
    if (!form.project_id || !form.name.trim()) {
      toast.error('Project and team name are required');
      return;
    }
    setBusy(true);
    try {
      await teamsApi.create({
        project_id: form.project_id,
        name: form.name.trim(),
        description: form.description || null,
        leader_id: form.leader_id || null,
        member_ids: form.member_ids,
      });
      toast.success('Team created', form.name);
      setCreateOpen(false);
      setForm({ project_id: '', name: '', description: '', leader_id: '', member_ids: [] });
      await teams.refetch();
    } catch (error) {
      toast.error('Could not create team', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const toggleMember = (id: string) =>
    setForm((current) => ({
      ...current,
      member_ids: current.member_ids.includes(id) ? current.member_ids.filter((item) => item !== id) : [...current.member_ids, id],
    }));

  const members: User[] = people.data?.items ?? [];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Teams"
        description="Teams group contributors under a leader so progress and workload roll up per squad."
        actions={
          canCreateProject(user) ? (
            <Button icon={<Plus className="h-4 w-4" />} onClick={() => setCreateOpen(true)}>
              New team
            </Button>
          ) : null
        }
      />

      <Tabs<'all' | 'mine'>
        tabs={[
          { value: 'all', label: 'All teams' },
          { value: 'mine', label: 'My teams' },
        ]}
        active={scope}
        onChange={setScope}
      />

      {teams.loading && !teams.data ? (
        <LoadingState label="Loading teams…" rows={4} />
      ) : teams.error ? (
        <ErrorState message={teams.error.message} onRetry={() => void teams.refetch()} />
      ) : !teams.data?.length ? (
        <Card>
          <EmptyState icon={<Users className="h-5 w-5" />} title="No teams yet" description="Create a team and assign a leader to start tracking squad progress." />
        </Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {teams.data.map((team) => (
            <Card key={team.id} className="p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <Link to={`/teams/${team.id}`} className="truncate text-sm font-semibold text-slate-900 hover:text-brand-600 dark:text-slate-100 dark:hover:text-brand-300">
                    {team.name}
                  </Link>
                  <p className="mt-0.5 truncate text-[11px] text-slate-500 dark:text-slate-400">
                    {projectsById.get(team.project_id) ?? team.project_name}
                  </p>
                </div>
                <Badge tone="neutral">{team.member_count} members</Badge>
              </div>
              <p className="mt-2 line-clamp-2 text-xs text-slate-500 dark:text-slate-400">{team.description || 'No description'}</p>
              <div className="mt-3 flex items-center gap-2">
                {team.leader ? (
                  <>
                    <Avatar name={team.leader.full_name} color={team.leader.avatar_color} size="xs" />
                    <span className="text-[11px] text-slate-600 dark:text-slate-300">{team.leader.full_name}</span>
                  </>
                ) : (
                  <span className="text-[11px] text-slate-400">No leader assigned</span>
                )}
              </div>
              <div className="mt-3 space-y-1.5">
                <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                  <span>
                    {team.completed_tasks}/{team.task_count} tasks
                  </span>
                  <span className="font-semibold text-slate-700 dark:text-slate-200">{team.progress}%</span>
                </div>
                <ProgressBar value={team.progress} />
              </div>
              <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2 text-[10px] text-slate-400 dark:border-slate-800">
                <span>Created {formatDate(team.created_at)}</span>
                <span className={team.open_blockers ? 'font-semibold text-rose-600 dark:text-rose-400' : ''}>{team.open_blockers} blockers</span>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create team"
        description="A team belongs to one project; members are added to the project automatically."
        size="lg"
        footer={
          <>
            <Button variant="secondary" onClick={() => setCreateOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button onClick={() => void createTeam()} loading={busy}>
              Create team
            </Button>
          </>
        }
      >
        <div className="space-y-3.5">
          <Field label="Project" required htmlFor="team-project">
            <Select id="team-project" value={form.project_id} onChange={(event) => setForm((f) => ({ ...f, project_id: event.target.value }))}>
              <option value="">Select project…</option>
              {(projects.data?.items ?? []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.key} · {project.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Team name" required htmlFor="team-name">
            <Input id="team-name" value={form.name} onChange={(event) => setForm((f) => ({ ...f, name: event.target.value }))} placeholder="Backend Squad" />
          </Field>
          <Field label="Description" htmlFor="team-description">
            <Textarea id="team-description" rows={2} value={form.description} onChange={(event) => setForm((f) => ({ ...f, description: event.target.value }))} />
          </Field>
          <Field label="Team leader" htmlFor="team-leader">
            <Select id="team-leader" value={form.leader_id} onChange={(event) => setForm((f) => ({ ...f, leader_id: event.target.value }))}>
              <option value="">Unassigned</option>
              {members.map((member) => (
                <option key={member.id} value={member.id}>
                  {member.full_name} · {member.role.replace('_', ' ')}
                </option>
              ))}
            </Select>
          </Field>
          <div>
            <p className="mb-1.5 text-xs font-medium text-slate-700 dark:text-slate-300">Members ({form.member_ids.length} selected)</p>
            <div className="max-h-44 space-y-1 overflow-y-auto rounded-lg border border-slate-200 p-2 dark:border-slate-700">
              {members.map((member) => (
                <label key={member.id} className="flex cursor-pointer items-center gap-2 rounded px-1.5 py-1 text-xs hover:bg-slate-50 dark:hover:bg-slate-800">
                  <input
                    type="checkbox"
                    checked={form.member_ids.includes(member.id)}
                    onChange={() => toggleMember(member.id)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-brand-600"
                  />
                  <span className="text-slate-700 dark:text-slate-200">{member.full_name}</span>
                  <span className="text-[10px] text-slate-400">{member.email}</span>
                </label>
              ))}
            </div>
          </div>
        </div>
      </Modal>
    </div>
  );
}
