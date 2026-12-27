import { useMemo, useState } from 'react';
import { ShieldAlert, ShieldCheck } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingState,
  Select,
  Table,
  Td,
  Th,
} from '@/components/ui';
import { PageHeader, StatCard } from '@/components/common';
import { useQuery } from '@/hooks/useQuery';
import { securityApi } from '@/services';
import { formatDateTime, timeAgo } from '@/utils/format';

const SEVERITY_TONE = {
  INFO: 'neutral',
  WARNING: 'warning',
  CRITICAL: 'danger',
} as const;

const EVENT_LABEL: Record<string, string> = {
  LOGIN_SUCCEEDED: 'Login succeeded',
  LOGIN_FAILED: 'Login failed',
  LOGOUT: 'Logout',
  REGISTERED: 'Account registered',
  TOKEN_REFRESHED: 'Token refreshed',
  REFRESH_REUSE_DETECTED: 'Refresh token reuse',
  SESSION_REVOKED: 'Session revoked',
  PASSWORD_CHANGED: 'Password changed',
  GITHUB_CONNECTED: 'GitHub connected',
  GITHUB_DISCONNECTED: 'GitHub disconnected',
  GITHUB_WEBHOOK_REJECTED: 'Webhook rejected',
  RATE_LIMITED: 'Rate limited',
  UNAUTHORIZED_ACCESS: 'Unauthorized access',
};

export default function SecurityPage() {
  const [filters, setFilters] = useState({ event_type: '', severity: '', search: '' });
  const [page, setPage] = useState(1);

  const params = useMemo(
    () => ({
      page,
      page_size: 25,
      event_type: filters.event_type || undefined,
      severity: filters.severity || undefined,
      search: filters.search || undefined,
    }),
    [filters, page],
  );

  const events = useQuery(
    (signal) => securityApi.events(params as Record<string, string | number | undefined>),
    [params],
  );

  const rows = events.data?.items ?? [];
  const total = events.data?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / 25));

  const counts = useMemo(() => {
    return rows.reduce(
      (acc, row) => {
        acc[row.severity] = (acc[row.severity] ?? 0) + 1;
        return acc;
      },
      {} as Record<string, number>,
    );
  }, [rows]);

  const eventTypes = useMemo(() => {
    const types = new Set(Object.keys(EVENT_LABEL));
    rows.forEach((row) => types.add(row.event_type));
    return Array.from(types).sort();
  }, [rows]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Security log"
        description="Authentication, session and integration events across the workspace. Written by the backend, never by the browser."
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Events on this page" value={rows.length} />
        <StatCard label="Critical" value={counts.CRITICAL ?? 0} tone={(counts.CRITICAL ?? 0) > 0 ? 'danger' : 'success'} />
        <StatCard label="Warnings" value={counts.WARNING ?? 0} tone={(counts.WARNING ?? 0) > 0 ? 'warning' : 'success'} />
        <StatCard label="Total matching" value={total} />
      </div>

      <Card>
        <CardHeader
          title="Audit trail"
          subtitle={events.data ? `Page ${events.data.page} of ${pageCount}` : 'Filter by type, severity or free text'}
          action={
            <Button size="sm" variant="secondary" onClick={() => void events.refetch()}>
              Refresh
            </Button>
          }
        />
        <div className="grid gap-3 px-5 pb-4 sm:grid-cols-3">
          <Field label="Event type" htmlFor="sec-type">
            <Select
              id="sec-type"
              value={filters.event_type}
              onChange={(event) => {
                setPage(1);
                setFilters((f) => ({ ...f, event_type: event.target.value }));
              }}
            >
              <option value="">All events</option>
              {eventTypes.map((type) => (
                <option key={type} value={type}>
                  {EVENT_LABEL[type] ?? type}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Severity" htmlFor="sec-severity">
            <Select
              id="sec-severity"
              value={filters.severity}
              onChange={(event) => {
                setPage(1);
                setFilters((f) => ({ ...f, severity: event.target.value }));
              }}
            >
              <option value="">All severities</option>
              <option value="INFO">Info</option>
              <option value="WARNING">Warning</option>
              <option value="CRITICAL">Critical</option>
            </Select>
          </Field>
          <Field label="Search" htmlFor="sec-search">
            <Input
              id="sec-search"
              value={filters.search}
              placeholder="email, ip, summary…"
              onChange={(event) => {
                setPage(1);
                setFilters((f) => ({ ...f, search: event.target.value }));
              }}
            />
          </Field>
        </div>

        {events.loading && !rows.length ? <LoadingState label="Loading security events…" /> : null}
        {events.error ? <ErrorState message={events.error.message} onRetry={() => void events.refetch()} /> : null}
        {!events.loading && !rows.length ? (
          <div className="px-5 pb-6">
            <EmptyState
              icon={<ShieldCheck className="h-6 w-6" />}
              title="No security events match"
              description="Try clearing the filters — events are recorded for every login, token refresh and integration change."
            />
          </div>
        ) : null}

        {rows.length ? (
          <Table>
            <thead>
              <tr>
                <Th>When</Th>
                <Th>Event</Th>
                <Th>Severity</Th>
                <Th>Summary</Th>
                <Th>Actor</Th>
                <Th>Origin</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <Td>
                    <span className="block text-xs text-slate-700 dark:text-slate-200">{timeAgo(row.created_at)}</span>
                    <span className="text-[10px] text-slate-400">{formatDateTime(row.created_at)}</span>
                  </Td>
                  <Td>
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-700 dark:text-slate-200">
                      {row.severity === 'CRITICAL' ? (
                        <ShieldAlert className="h-3.5 w-3.5 text-rose-500" />
                      ) : null}
                      {EVENT_LABEL[row.event_type] ?? row.event_type}
                    </span>
                  </Td>
                  <Td>
                    <Badge tone={SEVERITY_TONE[row.severity]}>{row.severity.toLowerCase()}</Badge>
                  </Td>
                  <Td>
                    <span className="block max-w-sm text-xs text-slate-600 dark:text-slate-300">{row.summary}</span>
                    {row.request_id ? (
                      <span className="text-[10px] text-slate-400">req {row.request_id}</span>
                    ) : null}
                  </Td>
                  <Td>{row.actor_email ?? 'anonymous'}</Td>
                  <Td>
                    <span className="block text-[11px] text-slate-600 dark:text-slate-300">{row.ip_address ?? '—'}</span>
                    <span className="block max-w-[160px] truncate text-[10px] text-slate-400">
                      {row.user_agent ?? 'unknown client'}
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : null}

        {pageCount > 1 ? (
          <div className="flex items-center justify-between px-5 py-3 text-xs text-slate-500 dark:text-slate-400">
            <span>
              Showing {(page - 1) * 25 + 1}–{Math.min(page * 25, total)} of {total}
            </span>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </Button>
              <Button size="sm" variant="secondary" disabled={page >= pageCount} onClick={() => setPage((p) => p + 1)}>
                Next
              </Button>
            </div>
          </div>
        ) : null}
      </Card>
    </div>
  );
}
