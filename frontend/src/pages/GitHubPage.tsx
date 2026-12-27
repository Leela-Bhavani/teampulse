import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  GitBranch,
  GitCommitHorizontal,
  GitPullRequest,
  KeyRound,
  Link2,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Unplug,
} from 'lucide-react';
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
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { useQuery } from '@/hooks/useQuery';
import { githubApi, projectsApi } from '@/services';
import { ApiError } from '@/services/api';
import { formatDate, timeAgo } from '@/utils/format';

function reviewTone(state: string | null): 'success' | 'warning' | 'neutral' | 'danger' {
  if (state === 'approved') return 'success';
  if (state === 'changes_requested') return 'danger';
  if (state === 'pending') return 'warning';
  return 'neutral';
}

export default function GitHubPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [projectId, setProjectId] = useState('');
  const [token, setToken] = useState('');
  const [repoToLink, setRepoToLink] = useState('');
  const [busy, setBusy] = useState(false);

  const status = useQuery((signal) => githubApi.status(), []);
  const projects = useQuery((signal) => projectsApi.list({ page_size: 100 }), []);
  const available = useQuery((signal) => githubApi.availableRepositories(), [], {
    skip: !status.data?.connected,
  });
  const linked = useQuery((signal) => githubApi.projectRepositories(projectId), [projectId], { skip: !projectId });
  const activity = useQuery((signal) => githubApi.projectActivity(projectId), [projectId], { skip: !projectId });

  useEffect(() => {
    if (!projectId && projects.data?.items.length) setProjectId(projects.data.items[0].id);
  }, [projects.data, projectId]);

  const refresh = useCallback(() => {
    void status.refetch();
    void available.refetch();
    void linked.refetch();
    void activity.refetch();
  }, [status, available, linked, activity]);

  useRealtimeRefresh(['github:'], refresh);

  const canManage = user?.role === 'ADMIN' || user?.role === 'PROJECT_MANAGER';
  const connected = status.data?.connected ?? false;

  const connect = async () => {
    setBusy(true);
    try {
      const result = await githubApi.connect(token.trim());
      toast.success('GitHub connected', `Signed in as ${result.github_login}`);
      setToken('');
      refresh();
    } catch (error) {
      toast.error('Could not connect', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const disconnect = async () => {
    setBusy(true);
    try {
      await githubApi.disconnect();
      toast.success('GitHub disconnected', 'The stored token was destroyed');
      refresh();
    } catch (error) {
      toast.error('Could not disconnect', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const linkRepository = async () => {
    if (!projectId || !repoToLink) return;
    setBusy(true);
    try {
      await githubApi.linkRepository(projectId, repoToLink);
      toast.success('Repository linked', `${repoToLink} → project`);
      setRepoToLink('');
      refresh();
    } catch (error) {
      toast.error('Could not link repository', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const unlink = async (repositoryId: string, fullName: string) => {
    setBusy(true);
    try {
      await githubApi.unlinkRepository(projectId, repositoryId);
      toast.success('Repository unlinked', fullName);
      refresh();
    } catch (error) {
      toast.error('Could not unlink', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const sync = async () => {
    if (!projectId) return;
    setBusy(true);
    try {
      const result = await githubApi.sync(projectId);
      toast.success(
        'Sync complete',
        `${result.commits_seen} commits · ${result.pull_requests_seen} PRs · ${result.links_created} new task link(s)`,
      );
      refresh();
    } catch (error) {
      toast.error('Sync failed', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const summary = activity.data?.summary ?? {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">GitHub integration</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Connect an account, attach repositories to projects, and link commits and pull requests to tasks.
          Tokens are encrypted at rest and never returned by the API.
        </p>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title={connected ? 'Connection' : 'Connect your GitHub account'}
            subtitle={
              connected
                ? `Signed in as ${status.data?.github_login ?? ''} · mode: ${status.data?.api_mode ?? 'mock'}`
                : 'Use a fine-grained personal access token with repository read access'
            }
            action={
              connected ? (
                <Button variant="secondary" size="sm" onClick={() => void disconnect()} loading={busy}>
                  <Unplug className="h-4 w-4" /> Disconnect
                </Button>
              ) : undefined
            }
          />
          {status.loading ? <LoadingState label="Checking connection…" rows={1} /> : null}
          {status.error ? <ErrorState message={status.error.message} onRetry={() => void status.refetch()} /> : null}
          {!connected && !status.loading ? (
            <div className="space-y-3 px-5 pb-5">
              <Field label="Personal access token" hint="Stored encrypted (Fernet/HKDF) — never logged or returned">
                <Input
                  type="password"
                  value={token}
                  onChange={(event) => setToken(event.target.value)}
                  placeholder="ghp_..."
                  autoComplete="off"
                />
              </Field>
              {status.data?.api_mode === 'mock' ? (
                <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-[11px] text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  This environment runs the deterministic <strong>mock</strong> GitHub client: any token is accepted,
                  no external request is made. Set <code>GITHUB_API_MODE=live</code> to use the official API.
                </p>
              ) : null}
              <div className="flex justify-end">
                <Button onClick={() => void connect()} loading={busy} disabled={token.trim().length < 8}>
                  <KeyRound className="h-4 w-4" /> Connect account
                </Button>
              </div>
            </div>
          ) : null}
          {connected ? (
            <div className="grid gap-3 px-5 pb-5 sm:grid-cols-3">
              {[
                { label: 'Tracked repositories', value: status.data?.tracked_repositories ?? 0 },
                {
                  label: 'Rate limit',
                  value:
                    status.data?.rate_limit_remaining !== null && status.data?.rate_limit_remaining !== undefined
                      ? `${status.data.rate_limit_remaining} / ${status.data.rate_limit_limit ?? '—'}`
                      : 'not sampled',
                },
                {
                  label: 'Limit resets',
                  value: status.data?.rate_limit_reset_at ? timeAgo(status.data.rate_limit_reset_at) : '—',
                },
              ].map((item) => (
                <div key={item.label} className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
                  <p className="text-[10px] uppercase tracking-wide text-slate-400">{item.label}</p>
                  <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">{item.value}</p>
                </div>
              ))}
            </div>
          ) : null}
        </Card>

        <Card>
          <CardHeader title="How linking works" subtitle="Task references in commits and PRs" />
          <div className="space-y-2 px-5 pb-5 text-xs text-slate-600 dark:text-slate-300">
            <p className="flex items-start gap-2">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
              Every task has a reference such as <code className="rounded bg-slate-100 px-1 dark:bg-slate-800">TP-6d891aff</code>.
            </p>
            <p className="flex items-start gap-2">
              <GitCommitHorizontal className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
              Mention it in a commit message or PR title and a sync (or signed webhook) links it automatically.
            </p>
            <p className="flex items-start gap-2">
              <GitPullRequest className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
              PR review and CI state are snapshotted so dashboards keep working during GitHub outages.
            </p>
            <p className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
              Webhooks must carry a valid HMAC signature; unsigned payloads are rejected and audited.
            </p>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Project repositories"
          subtitle="A repository is tracked against exactly one project"
          action={
            <div className="flex flex-wrap items-end gap-2">
              <Select
                value={projectId}
                onChange={(event) => setProjectId(event.target.value)}
                className="min-w-[200px]"
                aria-label="Project"
              >
                {(projects.data?.items ?? []).map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.key} · {project.name}
                  </option>
                ))}
              </Select>
              <Button size="sm" variant="secondary" onClick={() => void sync()} loading={busy} disabled={!projectId}>
                <RefreshCw className="h-4 w-4" /> Sync activity
              </Button>
            </div>
          }
        />
        {canManage && connected ? (
          <div className="flex flex-wrap items-end gap-2 px-5 pb-3">
            <Field label="Link a repository" htmlFor="link-repo">
              <Select
                id="link-repo"
                value={repoToLink}
                onChange={(event) => setRepoToLink(event.target.value)}
                className="min-w-[260px]"
              >
                <option value="">Select a repository…</option>
                {(available.data ?? [])
                  .filter((repo) => !repo.already_tracked)
                  .map((repo) => (
                    <option key={repo.full_name} value={repo.full_name}>
                      {repo.full_name}
                      {repo.private ? ' (private)' : ''}
                    </option>
                  ))}
              </Select>
            </Field>
            <Button size="sm" onClick={() => void linkRepository()} disabled={!repoToLink || busy}>
              <Link2 className="h-4 w-4" /> Link
            </Button>
          </div>
        ) : null}
        {linked.loading ? <LoadingState label="Loading repositories…" rows={1} /> : null}
        {!linked.loading && !(linked.data ?? []).length ? (
          <div className="px-5 pb-6">
            <EmptyState
              icon={<GitBranch className="h-6 w-6" />}
              title="No repositories linked"
              description="Link a repository to start surfacing commits and pull requests on this project."
            />
          </div>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Repository</Th>
                <Th>Branch</Th>
                <Th>Commits</Th>
                <Th>Pull requests</Th>
                <Th>Last synced</Th>
                <Th> </Th>
              </tr>
            </thead>
            <tbody>
              {(linked.data ?? []).map((repo) => (
                <tr key={repo.id}>
                  <Td>
                    <span className="font-medium text-slate-800 dark:text-slate-100">{repo.full_name}</span>
                    {repo.is_private ? <span className="ml-2"><Badge tone="neutral">private</Badge></span> : null}
                  </Td>
                  <Td>{repo.default_branch}</Td>
                  <Td>{repo.commit_count}</Td>
                  <Td>{repo.pull_request_count}</Td>
                  <Td>{repo.last_synced_at ? timeAgo(repo.last_synced_at) : 'never'}</Td>
                  <Td>
                    {canManage ? (
                      <button
                        type="button"
                        onClick={() => void unlink(repo.id, repo.full_name)}
                        className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-rose-600 dark:text-slate-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" /> unlink
                      </button>
                    ) : null}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Recent commits"
            subtitle={activity.data?.last_synced_at ? `synced ${timeAgo(activity.data.last_synced_at)}` : 'no sync yet'}
            action={
              activity.data?.stale ? <Badge tone="warning">snapshot stale</Badge> : undefined
            }
          />
          <div className="divide-y divide-slate-100 px-5 pb-4 dark:divide-slate-800">
            {(activity.data?.recent_commits ?? []).slice(0, 8).map((commit) => (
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
                    {commit.repository} · {commit.author_login ?? 'unknown'} ·{' '}
                    {commit.committed_at ? formatDate(commit.committed_at) : ''}
                  </p>
                </div>
              </div>
            ))}
            {!(activity.data?.recent_commits ?? []).length ? (
              <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
                No commits synced yet.
              </p>
            ) : null}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Pull requests"
            subtitle={`${summary.merged_pull_requests ?? 0} merged · ${summary.open_pull_requests ?? 0} open · ${
              summary.failing_checks ?? 0
            } failing checks`}
          />
          <div className="divide-y divide-slate-100 px-5 pb-4 dark:divide-slate-800">
            {(activity.data?.recent_pull_requests ?? []).slice(0, 8).map((pr) => (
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
                    <span>{pr.repository}</span>
                    <Badge tone={pr.state === 'merged' ? 'success' : pr.state === 'open' ? 'brand' : 'neutral'}>
                      {pr.state}
                    </Badge>
                    {pr.review_state ? <Badge tone={reviewTone(pr.review_state)}>{pr.review_state.replace('_', ' ')}</Badge> : null}
                    {pr.checks_state ? (
                      <Badge tone={pr.checks_state === 'success' ? 'success' : pr.checks_state === 'failure' ? 'danger' : 'warning'}>
                        ci {pr.checks_state}
                      </Badge>
                    ) : null}
                  </p>
                </div>
              </div>
            ))}
            {!(activity.data?.recent_pull_requests ?? []).length ? (
              <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
                No pull requests synced yet.
              </p>
            ) : null}
          </div>
        </Card>
      </div>

      {activity.data ? (
        <Card className="px-5 py-3">
          <p className="flex items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
            {summary.linked_commits ?? 0} commit(s) and {summary.linked_pull_requests ?? 0} pull request(s) are linked
            to tasks across {summary.repositories ?? 0} repository(ies) · {summary.contributors ?? 0} contributor(s)
          </p>
        </Card>
      ) : null}
    </div>
  );
}
