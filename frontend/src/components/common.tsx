import type { ReactNode } from 'react';
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react';
import { Badge, Card, ProgressBar } from '@/components/ui';
import {
  BLOCKER_STATUS_LABEL,
  BLOCKER_STATUS_STYLES,
  HEALTH_LABEL,
  HEALTH_STYLES,
  PRIORITY_STYLES,
  PROJECT_STATUS_LABEL,
  PROJECT_STATUS_STYLES,
  TASK_STATUSES,
} from '@/utils/constants';
import type { BlockerStatus, HealthStatus, Priority, ProjectStatus, TaskStatus } from '@/types';
import { clampPercent, titleCase } from '@/utils/format';

export function StatCard({
  label,
  value,
  hint,
  icon,
  trend,
  tone = 'brand',
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  icon?: ReactNode;
  trend?: { direction: 'up' | 'down' | 'flat'; label: string };
  tone?: 'brand' | 'success' | 'warning' | 'danger' | 'neutral';
}) {
  const tones: Record<string, string> = {
    brand: 'bg-brand-50 text-brand-600 dark:bg-brand-900/40 dark:text-brand-300',
    success: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-950 dark:text-emerald-300',
    warning: 'bg-amber-50 text-amber-600 dark:bg-amber-950 dark:text-amber-300',
    danger: 'bg-rose-50 text-rose-600 dark:bg-rose-950 dark:text-rose-300',
    neutral: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
  };
  const TrendIcon = trend?.direction === 'up' ? ArrowUpRight : trend?.direction === 'down' ? ArrowDownRight : Minus;
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</p>
          <p className="mt-1 text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">{value}</p>
          {hint ? <p className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">{hint}</p> : null}
        </div>
        {icon ? <span className={`rounded-lg p-2 ${tones[tone]}`}>{icon}</span> : null}
      </div>
      {trend ? (
        <div className="mt-3 flex items-center gap-1 text-[11px] font-medium text-slate-500 dark:text-slate-400">
          <TrendIcon className={`h-3.5 w-3.5 ${trend.direction === 'up' ? 'text-emerald-500' : trend.direction === 'down' ? 'text-rose-500' : 'text-slate-400'}`} />
          {trend.label}
        </div>
      ) : null}
    </Card>
  );
}

export function StatusPill({ status }: { status: TaskStatus }) {
  const meta = TASK_STATUSES.find((item) => item.value === status);
  return <Badge className={meta?.accent}>{meta?.label ?? titleCase(status)}</Badge>;
}

export function PriorityPill({ priority }: { priority: Priority }) {
  return <Badge className={PRIORITY_STYLES[priority]}>{titleCase(priority)}</Badge>;
}

export function ProjectStatusPill({ status }: { status: ProjectStatus }) {
  return <Badge className={PROJECT_STATUS_STYLES[status]}>{PROJECT_STATUS_LABEL[status]}</Badge>;
}

export function HealthPill({ status, score }: { status: HealthStatus; score?: number }) {
  return (
    <Badge className={HEALTH_STYLES[status]}>
      <span className="mr-0.5 inline-block h-1.5 w-1.5 rounded-full bg-current opacity-70" />
      {HEALTH_LABEL[status]}
      {typeof score === 'number' ? <span className="opacity-60">· {score}</span> : null}
    </Badge>
  );
}

export function BlockerStatusPill({ status }: { status: BlockerStatus }) {
  return <Badge className={BLOCKER_STATUS_STYLES[status]}>{BLOCKER_STATUS_LABEL[status]}</Badge>;
}

export function ProgressCell({ value, tone }: { value: number; tone?: 'brand' | 'success' | 'warning' | 'danger' }) {
  const resolvedTone = tone ?? (value >= 100 ? 'success' : value >= 40 ? 'brand' : 'warning');
  return (
    <div className="flex min-w-[7rem] items-center gap-2">
      <ProgressBar value={value} tone={resolvedTone} />
      <span className="w-9 shrink-0 text-right text-xs font-medium tabular-nums text-slate-600 dark:text-slate-300">
        {clampPercent(value)}%
      </span>
    </div>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  breadcrumb,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  breadcrumb?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {breadcrumb}
        <h1 className="truncate text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">{title}</h1>
        {description ? <p className="mt-1 max-w-3xl text-sm text-slate-500 dark:text-slate-400">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function SectionCard({
  title,
  subtitle,
  action,
  children,
  className = '',
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Card className={className}>
      <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-3.5 dark:border-slate-800">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h2>
          {subtitle ? <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{subtitle}</p> : null}
        </div>
        {action}
      </div>
      <div className="px-5 py-4">{children}</div>
    </Card>
  );
}

export function KeyValue({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</dt>
      <dd className="mt-0.5 text-sm text-slate-800 dark:text-slate-200">{children}</dd>
    </div>
  );
}
