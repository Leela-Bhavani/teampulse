import { useCallback, useState } from 'react';
import { OctagonAlert, Plus } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, Select, Table, Td, Th } from '@/components/ui';
import { BlockerStatusPill, PageHeader, PriorityPill, StatCard } from '@/components/common';
import { BlockerFormModal } from '@/components/blockers/BlockerFormModal';
import { BlockerDetailDrawer } from '@/components/blockers/BlockerDetailDrawer';
import { BLOCKER_STATUS_LABEL, PRIORITIES } from '@/utils/constants';
import { timeAgo, titleCase } from '@/utils/format';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { blockersApi, projectsApi } from '@/services';
import type { Blocker } from '@/types';

const STATUSES = ['OPEN', 'INVESTIGATING', 'RESOLVED', 'WONT_FIX'] as const;

export default function BlockersPage() {
  const toast = useToast();
  const [status, setStatus] = useState('');
  const [severity, setSeverity] = useState('');
  const [projectId, setProjectId] = useState('');
  const [openOnly, setOpenOnly] = useState(true);
  const [formOpen, setFormOpen] = useState(false);
  const [selected, setSelected] = useState<Blocker | null>(null);

  const blockers = useQuery(
    (signal) =>
      blockersApi.list({
        status: status || undefined,
        severity: severity || undefined,
        project_id: projectId || undefined,
        open_only: openOnly || undefined,
        page_size: 100,
      }),
    [status, severity, projectId, openOnly],
  );
  const projects = useQuery((signal) => projectsApi.list({ page_size: 100 }), []);

  const refresh = useCallback(() => void blockers.refetch(), [blockers]);
  useRealtimeRefresh(['blocker:'], refresh);

  const items = blockers.data?.items ?? [];
  const open = items.filter((item) => item.status === 'OPEN' || item.status === 'INVESTIGATING');
  const critical = open.filter((item) => item.severity === 'CRITICAL');

  return (
    <div className="space-y-4">
      <PageHeader
        title="Blockers"
        description="Issues impeding delivery. Critical and high severity reports notify the team leader and project manager instantly."
        actions={
          <Button icon={<Plus className="h-4 w-4" />} onClick={() => setFormOpen(true)}>
            Report blocker
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Open" value={open.length} tone="danger" hint="Open or investigating" />
        <StatCard label="Critical" value={critical.length} tone="danger" hint="Needs escalation" />
        <StatCard label="Resolved" value={items.filter((item) => item.status === 'RESOLVED').length} tone="success" />
        <StatCard label="Total tracked" value={blockers.data?.total ?? 0} tone="neutral" />
      </div>

      <Card className="p-3">
        <div className="flex flex-wrap items-center gap-2">
          <Select value={projectId} onChange={(event) => setProjectId(event.target.value)} aria-label="Filter by project" className="w-full sm:w-56">
            <option value="">All projects</option>
            {(projects.data?.items ?? []).map((project) => (
              <option key={project.id} value={project.id}>
                {project.key} · {project.name}
              </option>
            ))}
          </Select>
          <Select value={status} onChange={(event) => setStatus(event.target.value)} aria-label="Filter by status" className="w-full sm:w-40">
            <option value="">Any status</option>
            {STATUSES.map((item) => (
              <option key={item} value={item}>
                {BLOCKER_STATUS_LABEL[item]}
              </option>
            ))}
          </Select>
          <Select value={severity} onChange={(event) => setSeverity(event.target.value)} aria-label="Filter by severity" className="w-full sm:w-36">
            <option value="">Any severity</option>
            {PRIORITIES.map((item) => (
              <option key={item} value={item}>
                {titleCase(item)}
              </option>
            ))}
          </Select>
          <label className="inline-flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
            <input type="checkbox" checked={openOnly} onChange={(event) => setOpenOnly(event.target.checked)} className="h-3.5 w-3.5 rounded border-slate-300 text-brand-600" />
            Open only
          </label>
        </div>
      </Card>

      <Card>
        {blockers.loading && !blockers.data ? (
          <LoadingState label="Loading blockers…" rows={5} />
        ) : blockers.error ? (
          <ErrorState message={blockers.error.message} onRetry={() => void blockers.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<OctagonAlert className="h-5 w-5" />}
            title="No blockers"
            description="Nothing is currently blocking delivery for these filters."
            action={<Button size="sm" onClick={() => setFormOpen(true)}>Report blocker</Button>}
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Blocker</Th>
                <Th>Project</Th>
                <Th>Severity</Th>
                <Th>Status</Th>
                <Th>Reported by</Th>
                <Th>Age</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((blocker) => (
                <tr key={blocker.id} className="cursor-pointer transition hover:bg-slate-50 dark:hover:bg-slate-800/60" onClick={() => setSelected(blocker)}>
                  <Td>
                    <p className="text-sm font-medium text-slate-800 dark:text-slate-100">{blocker.title}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                      {blocker.task_title ?? 'Not linked to a task'}
                      {blocker.comment_count ? ` · ${blocker.comment_count} comment(s)` : ''}
                    </p>
                  </Td>
                  <Td>
                    <Badge tone="neutral">{blocker.project_name}</Badge>
                  </Td>
                  <Td>
                    <PriorityPill priority={blocker.severity} />
                  </Td>
                  <Td>
                    <BlockerStatusPill status={blocker.status} />
                  </Td>
                  <Td>
                    <span className="text-xs">{blocker.reported_by.full_name}</span>
                  </Td>
                  <Td>
                    <span className="text-xs text-slate-500 dark:text-slate-400">{timeAgo(blocker.created_at)}</span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <BlockerFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        projects={projects.data?.items ?? []}
        defaultProjectId={projectId || undefined}
        onSubmit={async (payload) => {
          await blockersApi.create(payload);
          toast.success('Blocker reported', 'Team leadership has been notified');
          await blockers.refetch();
        }}
      />

      <BlockerDetailDrawer blocker={selected} onClose={() => setSelected(null)} onChanged={refresh} />
    </div>
  );
}
