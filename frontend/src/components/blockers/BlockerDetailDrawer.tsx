import { useCallback, useEffect, useState } from 'react';
import { MessageSquare } from 'lucide-react';
import { Avatar, Badge, Button, Field, Modal, Select, Textarea } from '@/components/ui';
import { BlockerStatusPill, PriorityPill } from '@/components/common';
import { formatDateTime } from '@/utils/format';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { blockersApi } from '@/services';
import { ApiError } from '@/services/api';
import type { Blocker, BlockerComment } from '@/types';

const STATUSES = ['OPEN', 'INVESTIGATING', 'RESOLVED', 'WONT_FIX'];

export function BlockerDetailDrawer({
  blocker,
  onClose,
  onChanged,
}: {
  blocker: Blocker | null;
  onClose: () => void;
  onChanged: () => void;
}) {
  const { user } = useAuth();
  const toast = useToast();
  const [comments, setComments] = useState<BlockerComment[]>([]);
  const [body, setBody] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!blocker) return;
    try {
      setComments(await blockersApi.comments(blocker.id));
    } catch {
      setComments([]);
    }
  }, [blocker]);

  useEffect(() => {
    setBody('');
    void load();
  }, [blocker?.id, load]);

  if (!blocker) return null;

  const updateStatus = async (status: string) => {
    setBusy(true);
    try {
      await blockersApi.update(blocker.id, { status });
      toast.success('Blocker updated', `Status set to ${status.toLowerCase()}`);
      onChanged();
      onClose();
    } catch (error) {
      toast.error('Could not update blocker', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const addComment = async () => {
    if (!body.trim()) return;
    setBusy(true);
    try {
      await blockersApi.addComment(blocker.id, body.trim());
      setBody('');
      await load();
      onChanged();
    } catch (error) {
      toast.error('Could not add comment', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={Boolean(blocker)}
      onClose={onClose}
      title={blocker.title}
      description={`${blocker.project_name}${blocker.task_title ? ` · ${blocker.task_title}` : ''}`}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} size="sm">
            Close
          </Button>
          {blocker.status !== 'RESOLVED' ? (
            <Button size="sm" loading={busy} onClick={() => void updateStatus('RESOLVED')}>
              Mark resolved
            </Button>
          ) : null}
        </>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <BlockerStatusPill status={blocker.status} />
          <PriorityPill priority={blocker.severity} />
          <Badge tone="neutral">Reported by {blocker.reported_by.full_name}</Badge>
          {blocker.resolved_by ? <Badge tone="success">Resolved by {blocker.resolved_by.full_name}</Badge> : null}
        </div>

        <p className="whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">
          {blocker.description || 'No description provided.'}
        </p>

        <div className="grid gap-3 rounded-lg border border-slate-200 p-3 text-xs sm:grid-cols-3 dark:border-slate-800">
          <div>
            <p className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">Reported</p>
            <p className="mt-0.5 text-slate-800 dark:text-slate-200">{formatDateTime(blocker.created_at)}</p>
          </div>
          <div>
            <p className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">Last update</p>
            <p className="mt-0.5 text-slate-800 dark:text-slate-200">{formatDateTime(blocker.updated_at)}</p>
          </div>
          <div>
            <p className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">Resolved</p>
            <p className="mt-0.5 text-slate-800 dark:text-slate-200">{blocker.resolved_at ? formatDateTime(blocker.resolved_at) : '—'}</p>
          </div>
        </div>

        <div className="flex items-end gap-2">
          <div className="flex-1">
            <Field label="Update status" htmlFor="blocker-status">
              <Select
                id="blocker-status"
                value={blocker.status}
                onChange={(event) => void updateStatus(event.target.value)}
                disabled={busy}
              >
                {STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status.replace('_', ' ')}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
        </div>

        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            Comments ({comments.length})
          </p>
          {comments.length === 0 ? (
            <p className="text-xs text-slate-400">No comments yet.</p>
          ) : (
            comments.map((comment) => (
              <div key={comment.id} className="flex gap-2.5 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <Avatar name={comment.author.full_name} color={comment.author.avatar_color} size="sm" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-xs font-semibold text-slate-800 dark:text-slate-200">{comment.author.full_name}</p>
                    <span className="shrink-0 text-[10px] text-slate-400">{formatDateTime(comment.created_at)}</span>
                  </div>
                  <p className="mt-1 whitespace-pre-line text-xs text-slate-600 dark:text-slate-300">{comment.body}</p>
                </div>
              </div>
            ))
          )}
          <Textarea rows={2} value={body} onChange={(event) => setBody(event.target.value)} placeholder="Add an update for the team…" />
          <Button size="sm" onClick={() => void addComment()} loading={busy} disabled={!body.trim()} icon={<MessageSquare className="h-4 w-4" />}>
            Post update
          </Button>
        </div>
      </div>
    </Modal>
  );
}
