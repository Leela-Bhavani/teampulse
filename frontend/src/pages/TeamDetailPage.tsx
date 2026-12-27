import { useCallback, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Plus, Users } from 'lucide-react';
import { Avatar, Badge, Button, Card, EmptyState, ErrorState, LoadingState, Modal, ProgressBar, Table, Td, Th } from '@/components/ui';
import { PageHeader, SectionCard, StatCard } from '@/components/common';
import { MemberProgressChart } from '@/components/charts';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { teamsApi, usersApi } from '@/services';
import { ApiError } from '@/services/api';
import { ROLE_LABEL } from '@/utils/constants';
import { canManageTeam } from '@/utils/permissions';

export default function TeamDetailPage() {
  const { teamId = '' } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const [membersOpen, setMembersOpen] = useState(false);
  const [selection, setSelection] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const team = useQuery((signal) => teamsApi.get(teamId), [teamId]);
  const people = useQuery((signal) => usersApi.list({ page_size: 200 }), []);

  const refresh = useCallback(() => void team.refetch(), [team]);
  useRealtimeRefresh(['task:', 'team:'], refresh);

  if (team.loading && !team.data) return <LoadingState label="Loading team…" rows={5} />;
  if (team.error) return <ErrorState message={team.error.message} onRetry={() => void team.refetch()} />;
  if (!team.data) return null;

  const detail = team.data;
  const editable = canManageTeam(user, detail);

  const saveMembers = async () => {
    setBusy(true);
    try {
      await teamsApi.syncMembers(detail.id, selection);
      toast.success('Team members updated');
      setMembersOpen(false);
      await team.refetch();
    } catch (error) {
      toast.error('Could not update members', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <Link to="/teams" className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-700 dark:text-slate-400">
        <ArrowLeft className="h-3.5 w-3.5" /> All teams
      </Link>

      <PageHeader
        title={detail.name}
        description={detail.description ?? undefined}
        actions={
          <>
            <Badge tone="brand">{detail.project_name}</Badge>
            <Link to={`/projects/${detail.project_id}`} className="text-xs font-medium text-brand-600 hover:underline dark:text-brand-300">
              View project
            </Link>
            {editable ? (
              <Button
                size="sm"
                icon={<Plus className="h-4 w-4" />}
                onClick={() => {
                  setSelection(detail.members.map((member) => member.id));
                  setMembersOpen(true);
                }}
              >
                Manage members
              </Button>
            ) : null}
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Team progress" value={`${detail.progress}%`} hint={`${detail.completed_tasks}/${detail.task_count} tasks`} />
        <StatCard label="Members" value={detail.member_count} hint={detail.leader ? `Led by ${detail.leader.full_name}` : 'No leader assigned'} tone="neutral" />
        <StatCard label="Open blockers" value={detail.open_blockers} tone="danger" hint="Linked to team tasks" />
        <StatCard
          label="Overloaded"
          value={detail.workload.filter((entry) => entry.is_overloaded).length}
          hint={`of ${detail.workload.length} members`}
          tone="warning"
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <SectionCard title="Member progress" subtitle="Weighted completion per person" className="xl:col-span-2">
          <MemberProgressChart data={detail.workload.map((entry) => ({ full_name: entry.full_name, progress: entry.progress }))} />
        </SectionCard>

        <SectionCard title="Members" subtitle={`${detail.member_count} contributor(s)`}>
          {detail.members.length === 0 ? (
            <EmptyState icon={<Users className="h-5 w-5" />} title="No members yet" />
          ) : (
            <ul className="space-y-2">
              {detail.members.map((member) => (
                <li key={member.id} className="flex items-center gap-2">
                  <Avatar name={member.full_name} color={member.avatar_color} size="sm" />
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-slate-800 dark:text-slate-200">{member.full_name}</p>
                    <p className="truncate text-[10px] text-slate-400">{ROLE_LABEL[member.role]}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>

      <Card>
        <div className="border-b border-slate-100 px-5 py-3.5 dark:border-slate-800">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Workload</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Remaining effort above the configured threshold is flagged as overloaded (assignment decisions stay with the team leader).
          </p>
        </div>
        {detail.workload.length === 0 ? (
          <EmptyState title="No workload data" description="Assign tasks to team members to see workload." />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Member</Th>
                <Th>Assigned</Th>
                <Th>In progress</Th>
                <Th>Overdue</Th>
                <Th>Remaining hours</Th>
                <Th>Progress</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {detail.workload.map((entry) => (
                <tr key={entry.user_id}>
                  <Td>
                    <div className="flex items-center gap-2">
                      <Avatar name={entry.full_name} color={entry.avatar_color} size="xs" />
                      <span className="text-xs font-medium">{entry.full_name}</span>
                    </div>
                  </Td>
                  <Td>{entry.assigned_tasks}</Td>
                  <Td>{entry.in_progress_tasks}</Td>
                  <Td>
                    <span className={entry.overdue_tasks ? 'font-semibold text-rose-600 dark:text-rose-400' : ''}>{entry.overdue_tasks}</span>
                  </Td>
                  <Td>{entry.estimated_hours}h</Td>
                  <Td>
                    <ProgressBar value={entry.progress} showLabel />
                  </Td>
                  <Td>
                    {entry.is_overloaded ? <Badge tone="danger">Overloaded</Badge> : <Badge tone="success">Balanced</Badge>}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <Modal
        open={membersOpen}
        onClose={() => setMembersOpen(false)}
        title="Manage team members"
        description="The team leader is always kept on the roster."
        footer={
          <>
            <Button variant="secondary" onClick={() => setMembersOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button onClick={() => void saveMembers()} loading={busy}>
              Save members
            </Button>
          </>
        }
      >
        <div className="max-h-72 space-y-1 overflow-y-auto">
          {(people.data?.items ?? []).map((person) => (
            <label key={person.id} className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-xs hover:bg-slate-50 dark:hover:bg-slate-800">
              <input
                type="checkbox"
                checked={selection.includes(person.id)}
                onChange={() =>
                  setSelection((current) =>
                    current.includes(person.id) ? current.filter((id) => id !== person.id) : [...current, person.id],
                  )
                }
                className="h-3.5 w-3.5 rounded border-slate-300 text-brand-600"
              />
              <span className="text-slate-700 dark:text-slate-200">{person.full_name}</span>
              <span className="text-[10px] text-slate-400">{ROLE_LABEL[person.role]}</span>
            </label>
          ))}
        </div>
      </Modal>
    </div>
  );
}
