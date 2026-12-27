import { useCallback } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Gauge, TriangleAlert } from 'lucide-react';
import { Badge, Card, EmptyState, ErrorState, LoadingState, ProgressBar } from '@/components/ui';
import { HealthPill, PageHeader, ProjectStatusPill } from '@/components/common';
import { healthRulesDoc } from '@/utils/healthRules';
import { useQuery } from '@/hooks/useQuery';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { analyticsApi } from '@/services';

export default function HealthPage() {
  const { data, loading, error, refetch } = useQuery((signal) => analyticsApi.projectHealth(), []);
  const refresh = useCallback(() => void refetch(), [refetch]);
  useRealtimeRefresh(['task:', 'blocker:', 'project:'], refresh);

  const rows = data ?? [];
  const grouped = {
    DELAYED: rows.filter((row) => row.health.status === 'DELAYED'),
    AT_RISK: rows.filter((row) => row.health.status === 'AT_RISK'),
    ON_TRACK: rows.filter((row) => row.health.status === 'ON_TRACK'),
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Project health"
        description="A deterministic rule engine classifies every project and explains why. Thresholds are configurable through backend environment variables."
      />

      <Card className="p-4">
        <div className="flex items-center gap-2">
          <Gauge className="h-4 w-4 text-brand-600" />
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">How classification works</h2>
        </div>
        <div className="mt-2 grid gap-3 md:grid-cols-3">
          {healthRulesDoc.map((rule) => (
            <div key={rule.status} className="rounded-lg border border-slate-100 p-3 dark:border-slate-800">
              <HealthPill status={rule.status} />
              <ul className="mt-2 space-y-1">
                {rule.rules.map((item) => (
                  <li key={item} className="text-[11px] text-slate-600 dark:text-slate-300">
                    • {item}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Card>

      {loading && !data ? (
        <LoadingState label="Evaluating project health…" rows={4} />
      ) : error ? (
        <ErrorState message={error.message} onRetry={() => void refetch()} />
      ) : rows.length === 0 ? (
        <Card>
          <EmptyState icon={<Gauge className="h-5 w-5" />} title="No projects to evaluate" description="Create a project to see its health assessment." />
        </Card>
      ) : (
        <div className="space-y-4">
          {(['DELAYED', 'AT_RISK', 'ON_TRACK'] as const).map((bucket) => {
            const items = grouped[bucket];
            if (!items.length) return null;
            return (
              <div key={bucket} className="space-y-2">
                <div className="flex items-center gap-2">
                  <HealthPill status={bucket} />
                  <span className="text-xs text-slate-500 dark:text-slate-400">{items.length} project(s)</span>
                </div>
                <div className="grid gap-3 lg:grid-cols-2">
                  {items.map((row) => (
                    <Card key={row.id} className="p-4">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <Badge tone="brand">{row.key}</Badge>
                            <ProjectStatusPill status={row.status} />
                          </div>
                          <Link to={`/projects/${row.id}`} className="mt-1.5 block truncate text-sm font-semibold text-slate-900 hover:text-brand-600 dark:text-slate-100 dark:hover:text-brand-300">
                            {row.name}
                          </Link>
                        </div>
                        <div className="text-right">
                          <p className="text-lg font-semibold text-slate-900 dark:text-slate-50">{row.health.score}</p>
                          <p className="text-[10px] uppercase tracking-wide text-slate-400">health score</p>
                        </div>
                      </div>

                      <ProgressBar value={row.progress} showLabel className="mt-2" />

                      <div className="mt-3 space-y-1.5">
                        <p className="flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                          {bucket === 'ON_TRACK' ? <CheckCircle2 className="h-3 w-3 text-emerald-500" /> : <TriangleAlert className="h-3 w-3 text-amber-500" />}
                          Reasons
                        </p>
                        <ul className="space-y-0.5">
                          {row.health.reasons.map((reason) => (
                            <li key={reason} className="text-xs text-slate-600 dark:text-slate-300">
                              • {reason}
                            </li>
                          ))}
                        </ul>
                      </div>

                      {row.health.recommendations.length ? (
                        <div className="mt-2 space-y-1">
                          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Recommended</p>
                          <ul className="space-y-0.5">
                            {row.health.recommendations.map((item) => (
                              <li key={item} className="text-xs text-slate-600 dark:text-slate-300">
                                → {item}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : null}

                      <div className="mt-3 grid grid-cols-4 gap-1.5 border-t border-slate-100 pt-2 text-center dark:border-slate-800">
                        {[
                          ['Overdue', row.health.metrics.overdue_tasks ?? 0],
                          ['Blockers', row.health.metrics.open_blockers ?? 0],
                          ['Variance', `${row.health.metrics.schedule_variance ?? 0}`],
                          ['Days left', row.health.metrics.days_remaining ?? 0],
                        ].map(([label, value]) => (
                          <div key={String(label)}>
                            <p className="text-[10px] uppercase tracking-wide text-slate-400">{label}</p>
                            <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">{value}</p>
                          </div>
                        ))}
                      </div>
                    </Card>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
