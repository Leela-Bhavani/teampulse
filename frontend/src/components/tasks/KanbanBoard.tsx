import { useState } from 'react';
import { CalendarClock, GitBranch, GripVertical, OctagonAlert, Timer } from 'lucide-react';
import { Avatar, Badge } from '@/components/ui';
import { PriorityPill } from '@/components/common';
import { TASK_STATUSES } from '@/utils/constants';
import { formatShortDate } from '@/utils/format';
import type { Task, TaskBoard as TaskBoardType, TaskStatus } from '@/types';

interface Props {
  board: TaskBoardType | null;
  onOpenTask: (task: Task) => void;
  onMove: (task: Task, status: TaskStatus, position: number) => Promise<void>;
  canDrag: boolean;
}

export function KanbanBoard({ board, onOpenTask, onMove, canDrag }: Props) {
  const [dragging, setDragging] = useState<Task | null>(null);
  const [dragOverColumn, setDragOverColumn] = useState<TaskStatus | null>(null);

  if (!board) return null;

  const handleDrop = async (status: TaskStatus) => {
    setDragOverColumn(null);
    if (!dragging) return;
    const position = board.columns[status]?.length ?? 0;
    const task = dragging;
    setDragging(null);
    if (task.status === status && task.position === position) return;
    await onMove(task, status, position);
  };

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
      {TASK_STATUSES.map((column) => {
        const tasks = board.columns[column.value] ?? [];
        const isOver = dragOverColumn === column.value;
        return (
          <section
            key={column.value}
            aria-label={`${column.label} column`}
            onDragOver={(event) => {
              if (!canDrag) return;
              event.preventDefault();
              setDragOverColumn(column.value);
            }}
            onDragLeave={() => setDragOverColumn((current) => (current === column.value ? null : current))}
            onDrop={(event) => {
              event.preventDefault();
              void handleDrop(column.value);
            }}
            className={`flex min-h-[16rem] flex-col rounded-xl border bg-slate-50/70 transition dark:bg-slate-900/50 ${
              isOver ? 'border-brand-400 bg-brand-50/60 dark:border-brand-600 dark:bg-brand-950/30' : 'border-slate-200 dark:border-slate-800'
            }`}
          >
            <header className="flex items-center justify-between gap-2 border-b border-slate-200/70 px-3 py-2.5 dark:border-slate-800">
              <div className="flex items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${column.dot}`} />
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">{column.label}</h3>
              </div>
              <span className="rounded-full bg-white px-1.5 py-0.5 text-[10px] font-semibold text-slate-500 ring-1 ring-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700">
                {tasks.length}
              </span>
            </header>

            <div className="flex flex-1 flex-col gap-2 p-2">
              {tasks.length === 0 ? (
                <p className="px-1 py-6 text-center text-[11px] text-slate-400 dark:text-slate-500">No tasks</p>
              ) : (
                tasks.map((task) => (
                  <article
                    key={task.id}
                    draggable={canDrag}
                    onDragStart={() => setDragging(task)}
                    onDragEnd={() => {
                      setDragging(null);
                      setDragOverColumn(null);
                    }}
                    onClick={() => onOpenTask(task)}
                    className={`group cursor-pointer rounded-lg border border-slate-200 bg-white p-2.5 shadow-sm transition hover:border-brand-300 hover:shadow-card dark:border-slate-800 dark:bg-slate-900 dark:hover:border-brand-700 ${
                      dragging?.id === task.id ? 'opacity-50' : ''
                    } ${canDrag ? 'active:cursor-grabbing' : ''}`}
                  >
                    <div className="flex items-start justify-between gap-1.5">
                      <p className="line-clamp-2 text-xs font-semibold text-slate-800 dark:text-slate-100">{task.title}</p>
                      {canDrag ? <GripVertical className="h-3.5 w-3.5 shrink-0 text-slate-300 group-hover:text-slate-400" /> : null}
                    </div>
                    <p className="mt-1 text-[10px] font-medium uppercase tracking-wide text-slate-400">{task.project_key}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <PriorityPill priority={task.priority} />
                      {task.dependency_count > 0 ? (
                        <Badge tone="neutral">
                          <GitBranch className="h-2.5 w-2.5" /> {task.dependency_count}
                        </Badge>
                      ) : null}
                      {task.open_blockers > 0 ? (
                        <Badge tone="danger">
                          <OctagonAlert className="h-2.5 w-2.5" /> {task.open_blockers}
                        </Badge>
                      ) : null}
                    </div>
                    {task.progress > 0 ? (
                      <div className="mt-2 h-1 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                        <div className="h-full rounded-full bg-brand-500" style={{ width: `${task.progress}%` }} />
                      </div>
                    ) : null}
                    <div className="mt-2 flex items-center justify-between gap-2">
                      <span
                        className={`inline-flex items-center gap-1 text-[10px] ${
                          task.is_overdue ? 'font-semibold text-rose-600 dark:text-rose-400' : 'text-slate-500 dark:text-slate-400'
                        }`}
                      >
                        <CalendarClock className="h-3 w-3" /> {formatShortDate(task.due_date)}
                      </span>
                      <div className="flex items-center gap-1">
                        {task.estimated_hours ? (
                          <span className="inline-flex items-center gap-0.5 text-[10px] text-slate-400">
                            <Timer className="h-2.5 w-2.5" />
                            {task.estimated_hours}h
                          </span>
                        ) : null}
                        {task.assignee ? (
                          <Avatar name={task.assignee.full_name} color={task.assignee.avatar_color} size="xs" />
                        ) : (
                          <span className="text-[10px] text-slate-400">Unassigned</span>
                        )}
                      </div>
                    </div>
                  </article>
                ))
              )}
            </div>
          </section>
        );
      })}
    </div>
  );
}
