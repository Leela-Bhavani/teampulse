import { useCallback } from 'react';
import { GitBranch, GitCommitHorizontal, GitPullRequest, RefreshCw } from 'lucide-react';
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { githubApi } from '@/services';
import { ApiError } from '@/services/api';
import { formatDate, timeAgo } from '@/utils/format';

function reviewTone(state: string | null): 'success' | 'warning' | 'neutral' | 'danger' {
  if (state === 'approved') return 'success';
  if (state === 'changes_requested') return 'danger';
  if (state === 'pending') return 'warning';
  return 'neutral';
}

/**
 * Repository activity for a single project: commits, pull requests and their
 * review/CI state. Everything shown here is backend-synced data, so the panel
 * keeps working while GitHub is unreachable.
 */
export function ProjectCodePanel({ projectId, canSync = false }: { projectId: string; canSync?: boolean }) {
  const toast = useToast();
  const activity = useQuery((signal) => githubApi.projectActivity(projectId), [projectId]);

  const refresh = useCallback(() => void activity.refetch(), [activity]);
  useRealtimeRefresh(['github:'], refresh);

  const sync = async () => {
    try {
      const result = await githubApi.sync(projectId);
      toast.success(
        'GitHub synced',
        `${result.commits_seen} commits · ${result.pull_requests_seen} PRs · ${result.links_created} new link(s)`,
      );
      refresh();
    } catch (error) {
      toast.error('Sync failed', (error as ApiError).message);
    }
  };

  const data = activity.data;
  const summary = data?.summary ?? {};

  if (activity.loading && !data) return <LoadingState label="Loading repository activity…" rows={3} />;
  if (activity.error) return <ErrorState message={activity.error.message} onRetry={refresh} />;

  if (!data?.repositories.length) {
    return (
      <Card className="p-6">
        <EmptyState
          icon={<GitBranch className="h-6 w-6" />}
          title="No repository linked to this project"
          description="Link a GitHub repository from the Code activity page and its commits and pull requests will appear here."
        />
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader
          title="Connected repositories"
          subtitle={
            data.last_synced_at
              ? `Last synced ${timeAgo(data.last_synced_at)}${data.stale ? ' · snapshot is stale, trigger a sync' : ''}`
              : 'Never synced'
          }
          action={
            canSync ? (
              <Button size="sm" variant="secondary" onClick={() => void sync()}>
                <RefreshCw className="h-4 w-4" /> Sync now
              </Button>
            ) : (
              <Badge tone={data.stale ? 'warning' : 'success'}>{data.stale ? 'stale' : 'fresh'}</Badge>
            )
          }
        />
        <div className="grid gap-3 px-5 pb-5 sm:grid-cols-2 lg:grid-cols-4">
          {(data.repositories ?? []).map((repo) => (
            <div key={repo.id} className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
              <p className="truncate text-xs font-medium text-slate-800 dark:text-slate-100">{repo.full_name}</p>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                {repo.commit_count} commits · {repo.pull_request_count} PRs
              </p>
              <p className="text-[10px] text-slate-400">
                {repo.last_synced_at ? `synced ${timeAgo(repo.last_synced_at)}` : 'not synced'}
              </p>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Recent commits" subtitle={`${summary.linked_commits ?? 0} linked to tasks`} />
          <div className="divide-y divide-slate-100 px-5 pb-4 dark:divide-slate-800">
            {data.recent_commits.slice(0, 10).map((commit) => (
              <div key={`${commit.repository}-${commit.sha}`} className="flex items-start gap-2 py-2 text-xs">
                <GitCommitHorizontal className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                <div className="min-w-0 flex-1">
                  <a
                    href={commit.url}
                    target="_blank"
                    rel="noreferrer"
                    className="block truncate font-medium text-slate-700 hover:text-brand-600 dark:text-slate-200"
                  >
                    {commit.message.split('\n')[0]}
                  </a>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">
                    {commit.repository} · {commit.author_login ?? 'unknown'} · {formatDate(commit.committed_at)}
                  </p>
                </div>
              </div>
            ))}
            {!data.recent_commits.length ? (
              <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">No commits synced yet.</p>
            ) : null}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Pull requests"
            subtitle={`${summary.open_pull_requests ?? 0} open · ${summary.merged_pull_requests ?? 0} merged · ${
              summary.failing_checks ?? 0
            } failing CI`}
          />
          <div className="divide-y divide-slate-100 px-5 pb-4 dark:divide-slate-800">
            {data.recent_pull_requests.slice(0, 10).map((pr) => (
              <div key={`${pr.repository}-${pr.number}`} className="flex items-start gap-2 py-2 text-xs">
                <GitPullRequest className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                <div className="min-w-0 flex-1">
                  <a
                    href={pr.url}
                    target="_blank"
                    rel="noreferrer"
                    className="block truncate font-medium text-slate-700 hover:text-brand-600 dark:text-slate-200"
                  >
                    #{pr.number} {pr.title}
                  </a>
                  <p className="flex flex-wrap items-center gap-1 text-[11px] text-slate-500 dark:text-slate-400">
                    <Badge tone={pr.state === 'merged' ? 'success' : pr.state === 'open' ? 'brand' : 'neutral'}>
                      {pr.state}
                    </Badge>
                    {pr.review_state ? <Badge tone={reviewTone(pr.review_state)}>{pr.review_state.replace('_', ' ')}</Badge> : null}
                    {pr.checks_state ? (
                      <Badge tone={pr.checks_state === 'success' ? 'success' : pr.checks_state === 'failure' ? 'danger' : 'warning'}>
                        ci {pr.checks_state}
                      </Badge>
                    ) : null}
                    <span>
                      +{pr.additions ?? 0}/−{pr.deletions ?? 0}
                    </span>
                  </p>
                </div>
              </div>
            ))}
            {!data.recent_pull_requests.length ? (
              <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">No pull requests synced yet.</p>
            ) : null}
          </div>
        </Card>
      </div>
    </div>
  );
}
