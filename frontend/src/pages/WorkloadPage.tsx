import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ArrowRight, CheckCircle2, Plus, Scale, Trash2, Users } from 'lucide-react';
import {
  Avatar,
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingState,
  ProgressBar,
  Select,
  Table,
  Td,
  Th,
} from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { useQuery } from '@/hooks/useQuery';
import { projectsApi, usersApi, workloadApi } from '@/services';
import { ApiError } from '@/services/api';
import type { WorkloadRecommendation, WorkloadStatus } from '@/types';
import { formatDate } from '@/utils/format';

const STATUS_TONE: Record<WorkloadStatus, 'danger' | 'warning' | 'success' | 'neutral'> = {
  OVERLOADED: 'danger',
  WARNING: 'warning',
  BALANCED: 'success',
  UNDERUTILISED: 'neutral',
};

const STATUS_LABEL: Record<WorkloadStatus, string> = {
  OVERLOADED: 'Overloaded',
  WARNING: 'Near capacity',
  BALANCED: 'Balanced',
  UNDERUTILISED: 'Has headroom',
};

export default function WorkloadPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [projectId, setProjectId] = useState('');
  const [approving, setApproving] = useState<WorkloadRecommendation | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [availabilityOpen, setAvailabilityOpen] = useState(false);
  const [form, setForm] = useState({ user_id: '', start_date: '', end_date: '', hours_per_day: '8', reason: '' });

  const projects = useQuery((signal) => projectsApi.list({ page_size: 100 }), []);
  // the people directory is planner-only, so developers simply get no picker
  const canApprove = user?.role === 'ADMIN' || user?.role === 'PROJECT_MANAGER' || user?.role === 'TEAM_LEADER';
  const people = useQuery((signal) => usersApi.list({ page_size: 200 }), [], { skip: !canApprove });

  useEffect(() => {
    if (!projectId && projects.data?.items.length) setProjectId(projects.data.items[0].id);
  }, [projects.data, projectId]);

  const params = useMemo(() => (projectId ? { project_id: projectId } : undefined), [projectId]);
  const capacity = useQuery((signal) => workloadApi.capacity(params), [projectId]);
  const recommendations = useQuery((signal) => workloadApi.recommendations(params), [projectId]);
  const availability = useQuery((signal) => workloadApi.availability(), []);

  const refresh = useCallback(() => {
    void capacity.refetch();
    void recommendations.refetch();
    void availability.refetch();
  }, [capacity, recommendations, availability]);

  useRealtimeRefresh(['task:'], refresh);

  const entries = capacity.data?.entries ?? [];
  const recs = recommendations.data?.recommendations ?? [];
  const totals = capacity.data?.totals;

  const approve = async () => {
    if (!approving || !approving.task_id || !approving.to_user_id) return;
    setBusy(true);
    try {
      const result = await workloadApi.apply(approving.task_id, approving.to_user_id, note || undefined);
      toast.success('Task reassigned', `${result.title} → ${result.assignee_name}`);
      setApproving(null);
      setNote('');
      refresh();
    } catch (error) {
      toast.error('Could not reassign', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const addAvailability = async () => {
    setBusy(true);
    try {
      await workloadApi.addAvailability({
        user_id: form.user_id || user?.id,
        start_date: form.start_date,
        end_date: form.end_date,
        hours_per_day: Number(form.hours_per_day),
        reason: form.reason || null,
      });
      toast.success('Availability recorded', 'Capacity now accounts for this window');
      setAvailabilityOpen(false);
      setForm({ user_id: '', start_date: '', end_date: '', hours_per_day: '8', reason: '' });
      refresh();
    } catch (error) {
      toast.error('Could not save availability', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const removeAvailability = async (id: string) => {
    try {
      await workloadApi.removeAvailability(id);
      toast.success('Availability window removed');
      refresh();
    } catch (error) {
      toast.error('Could not remove', (error as ApiError).message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Workload &amp; distribution</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Load is weighted by task estimates, priority and due-date pressure against real availability.
            Recommendations are advisory — nothing moves without your approval.
          </p>
        </div>
        <div className="flex items-end gap-2">
          <Field label="Project" htmlFor="workload-project">
            <Select
              id="workload-project"
              value={projectId}
              onChange={(event) => setProjectId(event.target.value)}
              className="min-w-[220px]"
            >
              {(projects.data?.items ?? []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.key} · {project.name}
                </option>
              ))}
            </Select>
          </Field>
          <Button variant="secondary" onClick={() => setAvailabilityOpen((open) => !open)}>
            <Plus className="h-4 w-4" /> Availability
          </Button>
        </div>
      </div>

      {totals ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { label: 'People', value: totals.people, tone: 'text-slate-900 dark:text-slate-100' },
            { label: 'Overloaded', value: totals.overloaded, tone: 'text-rose-600 dark:text-rose-400' },
            { label: 'Near capacity', value: totals.warning, tone: 'text-amber-600 dark:text-amber-400' },
            { label: 'Total load (h)', value: totals.total_load_hours, tone: 'text-slate-900 dark:text-slate-100' },
          ].map((stat) => (
            <Card key={stat.label} className="px-4 py-3">
              <p className="text-[10px] uppercase tracking-wide text-slate-400">{stat.label}</p>
              <p className={`mt-1 text-xl font-semibold ${stat.tone}`}>{stat.value}</p>
            </Card>
          ))}
        </div>
      ) : null}

      {availabilityOpen ? (
        <Card>
          <CardHeader title="Record availability" subtitle="Time off reduces capacity in the planning horizon" />
          <div className="grid gap-3 px-5 pb-5 sm:grid-cols-2 lg:grid-cols-5">
            <Field label="Person" htmlFor="avail-user">
              <Select
                id="avail-user"
                value={form.user_id || user?.id || ''}
                onChange={(event) => setForm((f) => ({ ...f, user_id: event.target.value }))}
              >
                {(people.data?.items ?? []).map((person) => (
                  <option key={person.id} value={person.id}>
                    {person.full_name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="From" htmlFor="avail-start">
              <Input
                id="avail-start"
                type="date"
                value={form.start_date}
                onChange={(event) => setForm((f) => ({ ...f, start_date: event.target.value }))}
              />
            </Field>
            <Field label="To" htmlFor="avail-end">
              <Input
                id="avail-end"
                type="date"
                value={form.end_date}
                onChange={(event) => setForm((f) => ({ ...f, end_date: event.target.value }))}
              />
            </Field>
            <Field label="Hours away / day" htmlFor="avail-hours">
              <Input
                id="avail-hours"
                type="number"
                min={0}
                max={24}
                value={form.hours_per_day}
                onChange={(event) => setForm((f) => ({ ...f, hours_per_day: event.target.value }))}
              />
            </Field>
            <Field label="Reason" htmlFor="avail-reason">
              <Input
                id="avail-reason"
                value={form.reason}
                onChange={(event) => setForm((f) => ({ ...f, reason: event.target.value }))}
                placeholder="Annual leave"
              />
            </Field>
          </div>
          <div className="flex justify-end gap-2 px-5 pb-5">
            <Button variant="secondary" onClick={() => setAvailabilityOpen(false)}>
              Cancel
            </Button>
            <Button onClick={() => void addAvailability()} loading={busy} disabled={!form.start_date || !form.end_date}>
              Save availability
            </Button>
          </div>
        </Card>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Capacity vs load"
            subtitle={
              capacity.data
                ? `${capacity.data.horizon_start} → ${capacity.data.horizon_end} · priority factors ${Object.entries(
                    capacity.data.priority_factors,
                  )
                    .map(([key, value]) => `${key.toLowerCase()} ×${value}`)
                    .join(', ')}`
                : 'Weighted utilisation per person'
            }
          />
          {capacity.loading ? <LoadingState label="Computing capacity…" /> : null}
          {capacity.error ? <ErrorState message={capacity.error.message} onRetry={() => void capacity.refetch()} /> : null}
          {entries.length ? (
            <Table>
              <thead>
                <tr>
                  <Th>Person</Th>
                  <Th>Open</Th>
                  <Th>Load</Th>
                  <Th>Capacity</Th>
                  <Th className="w-40">Utilisation</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <tr key={entry.user_id}>
                    <Td>
                      <span className="flex items-center gap-2">
                        <Avatar name={entry.full_name} color={entry.avatar_color} size="sm" />
                        <span>
                          <span className="block text-xs font-medium text-slate-800 dark:text-slate-100">
                            {entry.full_name}
                          </span>
                          <span className="text-[11px] text-slate-400">{entry.role.replace('_', ' ').toLowerCase()}</span>
                        </span>
                      </span>
                    </Td>
                    <Td>{entry.open_tasks}</Td>
                    <Td>{entry.weighted_load_hours}h</Td>
                    <Td>
                      {entry.capacity.effective_capacity_hours}h
                      {entry.capacity.time_off_hours > 0 ? (
                        <span className="ml-1 text-[10px] text-amber-600 dark:text-amber-400">
                          (−{entry.capacity.time_off_hours}h away)
                        </span>
                      ) : null}
                    </Td>
                    <Td>
                      <ProgressBar
                        value={Math.min(100, entry.utilisation)}
                        tone={
                          entry.status === 'OVERLOADED'
                            ? 'danger'
                            : entry.status === 'WARNING'
                              ? 'warning'
                              : 'brand'
                        }
                        showLabel
                      />
                      <span className="text-[10px] text-slate-400">{entry.utilisation}% weighted</span>
                    </Td>
                    <Td>
                      <Badge tone={STATUS_TONE[entry.status]}>{STATUS_LABEL[entry.status]}</Badge>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          ) : null}
        </Card>

        <Card>
          <CardHeader title="Your availability" subtitle="Time off you declared — it reduces your capacity" />
          <div className="space-y-2 px-4 pb-4">
            {(availability.data ?? []).length ? (
              (availability.data ?? []).map((window) => (
                <div
                  key={window.id}
                  className="flex items-start justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
                >
                  <div>
                    <p className="font-medium text-slate-700 dark:text-slate-200">
                      {formatDate(window.start_date)} → {formatDate(window.end_date)}
                    </p>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      {window.hours_per_day}h/day away{window.reason ? ` · ${window.reason}` : ''}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void removeAvailability(window.id)}
                    className="text-slate-400 transition hover:text-rose-600"
                    aria-label="Remove availability window"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            ) : (
              <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">
                You have not declared any time off.
              </p>
            )}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Rebalancing recommendations"
          subtitle={
            recommendations.data
              ? `${recommendations.data.summary.actionable} actionable · ${recommendations.data.summary.needs_escalation} need escalation · target ≤ ${recommendations.data.thresholds.target_percent}%`
              : 'Explainable, human-approved task moves'
          }
          action={
            <Button size="sm" variant="secondary" onClick={() => void recommendations.refetch()}>
              Recompute
            </Button>
          }
        />
        {recommendations.loading ? <LoadingState label="Analysing workload…" rows={2} /> : null}
        {recommendations.error ? (
          <ErrorState message={recommendations.error.message} onRetry={() => void recommendations.refetch()} />
        ) : null}
        {!recommendations.loading && !recs.length ? (
          <div className="px-5 pb-6">
            <EmptyState
              icon={<Scale className="h-6 w-6" />}
              title="Workload is balanced"
              description="Nobody in this scope is above the overload threshold, so there is nothing to redistribute."
            />
          </div>
        ) : null}
        <div className="space-y-3 px-5 pb-5">
          {recs.map((rec) => (
            <div
              key={rec.id}
              className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  {rec.task_id ? (
                    <>
                      <Badge tone="brand">{rec.priority?.toLowerCase()}</Badge>
                      <span className="font-medium text-slate-900 dark:text-slate-100">{rec.task_title}</span>
                      <span className="inline-flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
                        {rec.from_user_name} <ArrowRight className="h-3 w-3" /> {rec.to_user_name}
                      </span>
                    </>
                  ) : (
                    <>
                      <AlertTriangle className="h-4 w-4 text-amber-500" />
                      <span className="font-medium text-slate-900 dark:text-slate-100">
                        Escalation needed for {rec.from_user_name}
                      </span>
                    </>
                  )}
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-xs text-slate-500 dark:text-slate-400">
                    {rec.from_utilisation}% → {rec.from_utilisation_after}% ·{' '}
                    {rec.to_utilisation !== null ? `${rec.to_utilisation}% → ${rec.to_utilisation_after}%` : 'n/a'}
                  </span>
                  {rec.task_id && canApprove ? (
                    <Button size="sm" onClick={() => setApproving(rec)}>
                      <CheckCircle2 className="h-4 w-4" /> Approve move
                    </Button>
                  ) : null}
                </div>
              </div>
              <ul className="mt-3 space-y-1 text-xs text-slate-600 dark:text-slate-300">
                {rec.reasons.map((reason) => (
                  <li key={reason} className="flex gap-2">
                    <span className="mt-1 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
                    <span>{reason}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {recs.length ? (
            <p className="flex items-center gap-2 text-[11px] text-slate-400">
              <Users className="h-3 w-3" /> TeamPulse never reassigns work automatically — every move requires an
              explicit approval and is written to the audit trail.
            </p>
          ) : null}
        </div>
      </Card>

      <ConfirmDialog
        open={Boolean(approving)}
        title="Approve this reassignment?"
        description={
          approving
            ? `Move “${approving.task_title}” from ${approving.from_user_name} to ${approving.to_user_name}. Both people are notified and the change is audited.`
            : ''
        }
        confirmLabel="Reassign task"
        onConfirm={() => void approve()}
        onCancel={() => {
          setApproving(null);
          setNote('');
        }}
        loading={busy}
      />
      {approving ? (
        <div className="fixed inset-x-0 bottom-24 z-40 mx-auto max-w-md px-4">
          <Input
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder="Optional note for the audit trail"
            className="shadow-lg"
          />
        </div>
      ) : null}
    </div>
  );
}
