import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, Tabs } from '@/components/ui';
import { PageHeader } from '@/components/common';
import { NOTIFICATION_META } from '@/utils/constants';
import { formatDateTime, timeAgo } from '@/utils/format';
import { useNotifications } from '@/context/NotificationsContext';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { notificationsApi } from '@/services';

export default function NotificationsPage() {
  const [filter, setFilter] = useState<'all' | 'unread'>('all');
  const [page, setPage] = useState(1);
  const { unread, markRead, markAllRead } = useNotifications();
  const toast = useToast();
  const navigate = useNavigate();

  const { data, loading, error, refetch } = useQuery(
    (signal) => notificationsApi.list({ unread_only: filter === 'unread' || undefined, page, page_size: 20 }),
    [filter, page],
  );

  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / (data?.page_size ?? 20)));

  return (
    <div className="space-y-4">
      <PageHeader
        title="Notifications"
        description="Task assignments, completions, blockers, dependency delays and deadline warnings — delivered live over WebSockets."
        actions={
          <Button
            variant="secondary"
            icon={<CheckCheck className="h-4 w-4" />}
            disabled={unread === 0}
            onClick={async () => {
              await markAllRead();
              toast.success('All notifications marked as read');
              await refetch();
            }}
          >
            Mark all read
          </Button>
        }
      />

      <Tabs<'all' | 'unread'>
        tabs={[
          { value: 'all', label: 'All', count: data?.total },
          { value: 'unread', label: 'Unread', count: unread },
        ]}
        active={filter}
        onChange={(value) => {
          setFilter(value);
          setPage(1);
        }}
      />

      <Card>
        {loading && !data ? (
          <LoadingState label="Loading notifications…" rows={5} />
        ) : error ? (
          <ErrorState message={error.message} onRetry={() => void refetch()} />
        ) : !data?.items.length ? (
          <EmptyState icon={<Bell className="h-5 w-5" />} title="Nothing to show" description="You are all caught up." />
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.items.map((item) => {
              const meta = NOTIFICATION_META[item.type];
              return (
                <li key={item.id} className={`flex items-start gap-3 px-5 py-3.5 ${item.is_read ? '' : 'bg-brand-50/40 dark:bg-brand-900/10'}`}>
                  <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${item.is_read ? 'bg-slate-300 dark:bg-slate-600' : 'bg-brand-500'}`} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">{item.title}</p>
                      <span className={`text-[10px] font-medium uppercase tracking-wide ${meta.tone}`}>{meta.label}</span>
                      {!item.is_read ? <Badge tone="brand">New</Badge> : null}
                    </div>
                    <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">{item.message}</p>
                    <p className="mt-1 text-[10px] text-slate-400">
                      {formatDateTime(item.created_at)} · {timeAgo(item.created_at)}
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    {item.link ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={async () => {
                          if (!item.is_read) await markRead(item.id);
                          navigate(item.link as string);
                        }}
                      >
                        Open
                      </Button>
                    ) : null}
                    {!item.is_read ? (
                      <Button variant="ghost" size="sm" onClick={async () => { await markRead(item.id); await refetch(); }}>
                        Mark read
                      </Button>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>

      {pages > 1 ? (
        <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <span>
            Page {data?.page} of {pages}
          </span>
          <div className="flex gap-2">
            <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage((current) => current - 1)}>
              Previous
            </Button>
            <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => setPage((current) => current + 1)}>
              Next
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
