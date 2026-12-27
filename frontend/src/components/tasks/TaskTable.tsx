import { CalendarClock, GitBranch, OctagonAlert } from 'lucide-react';
import { Avatar, Badge, Table, Td, Th } from '@/components/ui';
import { PriorityPill, ProgressCell, StatusPill } from '@/components/common';
import { formatDate } from '@/utils/format';
import type { Task } from '@/types';

export function TaskTable({ tasks, onOpenTask }: { tasks: Task[]; onOpenTask: (task: Task) => void }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Task</Th>
          <Th>Project</Th>
          <Th>Assignee</Th>
          <Th>Status</Th>
          <Th>Priority</Th>
          <Th>Due</Th>
          <Th>Progress</Th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
        {tasks.map((task) => (
          <tr
            key={task.id}
            className="cursor-pointer transition hover:bg-slate-50 dark:hover:bg-slate-800/60"
            onClick={() => onOpenTask(task)}
          >
            <Td>
              <div className="flex items-start gap-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-100">{task.title}</p>
                  <p className="mt-0.5 flex items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
                    {task.team_name ?? 'No team'}
                    {task.dependency_count > 0 ? (
                      <span className="inline-flex items-center gap-0.5">
                        <GitBranch className="h-3 w-3" /> {task.dependency_count}
                      </span>
                    ) : null}
                    {task.open_blockers > 0 ? (
                      <span className="inline-flex items-center gap-0.5 text-rose-500">
                        <OctagonAlert className="h-3 w-3" /> {task.open_blockers}
                      </span>
                    ) : null}
                  </p>
                </div>
              </div>
            </Td>
            <Td>
              <Badge tone="neutral">{task.project_key}</Badge>
            </Td>
            <Td>
              {task.assignee ? (
                <div className="flex items-center gap-2">
                  <Avatar name={task.assignee.full_name} color={task.assignee.avatar_color} size="xs" />
                  <span className="truncate text-xs">{task.assignee.full_name}</span>
                </div>
              ) : (
                <span className="text-xs text-slate-400">Unassigned</span>
              )}
            </Td>
            <Td>
              <StatusPill status={task.status} />
            </Td>
            <Td>
              <PriorityPill priority={task.priority} />
            </Td>
            <Td>
              <span
                className={`inline-flex items-center gap-1 whitespace-nowrap text-xs ${
                  task.is_overdue ? 'font-semibold text-rose-600 dark:text-rose-400' : 'text-slate-600 dark:text-slate-300'
                }`}
              >
                <CalendarClock className="h-3.5 w-3.5" />
                {formatDate(task.due_date)}
              </span>
            </Td>
            <Td>
              <ProgressCell value={task.progress} />
            </Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
