import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { CountByKey, TeamProgressRow, TrendPoint } from '@/types';
import { CHART_COLORS } from '@/utils/constants';
import { formatShortDate } from '@/utils/format';

const STATUS_COLORS: Record<string, string> = {
  TODO: '#94a3b8',
  IN_PROGRESS: '#3b82f6',
  IN_REVIEW: '#f59e0b',
  COMPLETED: '#10b981',
  BLOCKED: '#ef4444',
};

const PRIORITY_COLORS: Record<string, string> = {
  LOW: '#94a3b8',
  MEDIUM: '#0ea5e9',
  HIGH: '#f97316',
  CRITICAL: '#e11d48',
};

const AXIS_STYLE = { fontSize: 11, fill: '#94a3b8' };

const tooltipStyle = {
  borderRadius: 10,
  border: '1px solid #e2e8f0',
  fontSize: 12,
  boxShadow: '0 10px 30px -12px rgb(15 23 42 / 0.25)',
};

export function TaskStatusDonut({ data }: { data: CountByKey[] }) {
  const filtered = data.filter((item) => item.count > 0);
  if (!filtered.length) {
    return <ChartEmpty message="No task data yet" />;
  }
  return (
    <ResponsiveContainer width="100%" height={240}>
      <PieChart>
        <Pie data={filtered} dataKey="count" nameKey="key" innerRadius={58} outerRadius={88} paddingAngle={2} strokeWidth={0}>
          {filtered.map((entry) => (
            <Cell key={entry.key} fill={STATUS_COLORS[entry.key] ?? CHART_COLORS[0]} />
          ))}
        </Pie>
        <Tooltip contentStyle={tooltipStyle} formatter={(value: number, name: string) => [value, name.replace(/_/g, ' ')]} />
        <Legend
          verticalAlign="bottom"
          height={28}
          formatter={(value: string) => <span style={{ fontSize: 11, color: '#64748b' }}>{value.replace(/_/g, ' ')}</span>}
        />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function PriorityBars({ data }: { data: CountByKey[] }) {
  return (
    <ResponsiveContainer width="100%" height={200}>
      <BarChart data={data} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
        <XAxis dataKey="key" tick={AXIS_STYLE} tickLine={false} axisLine={false} />
        <YAxis tick={AXIS_STYLE} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip contentStyle={tooltipStyle} />
        <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={44}>
          {data.map((entry) => (
            <Cell key={entry.key} fill={PRIORITY_COLORS[entry.key] ?? CHART_COLORS[0]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function CompletionTrend({ data }: { data: TrendPoint[] }) {
  const formatted = data.map((point) => ({ ...point, label: formatShortDate(point.date) }));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={formatted} margin={{ top: 10, right: 12, left: -18, bottom: 0 }}>
        <defs>
          <linearGradient id="createdFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#6366f1" stopOpacity={0.28} />
            <stop offset="100%" stopColor="#6366f1" stopOpacity={0.02} />
          </linearGradient>
          <linearGradient id="completedFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#10b981" stopOpacity={0.3} />
            <stop offset="100%" stopColor="#10b981" stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
        <XAxis dataKey="label" tick={AXIS_STYLE} tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={24} />
        <YAxis tick={AXIS_STYLE} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip contentStyle={tooltipStyle} />
        <Legend formatter={(value: string) => <span style={{ fontSize: 11, color: '#64748b' }}>{value}</span>} />
        <Area type="monotone" dataKey="created" name="Created" stroke="#6366f1" fill="url(#createdFill)" strokeWidth={2} />
        <Area type="monotone" dataKey="completed" name="Completed" stroke="#10b981" fill="url(#completedFill)" strokeWidth={2} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function TeamProgressChart({ data }: { data: TeamProgressRow[] }) {
  if (!data.length) return <ChartEmpty message="No teams yet" />;
  const rows = data.map((row) => ({ name: row.team_name, progress: row.progress, remaining: 100 - row.progress }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(200, rows.length * 46)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
        <XAxis type="number" domain={[0, 100]} tick={AXIS_STYLE} tickLine={false} axisLine={false} unit="%" />
        <YAxis type="category" dataKey="name" width={140} tick={AXIS_STYLE} tickLine={false} axisLine={false} />
        <Tooltip contentStyle={tooltipStyle} formatter={(value: number, name: string) => [`${value}%`, name === 'progress' ? 'Complete' : 'Remaining']} />
        <Bar dataKey="progress" stackId="a" fill="#4f46e5" radius={[0, 0, 0, 0]} maxBarSize={18} />
        <Bar dataKey="remaining" stackId="a" fill="#e2e8f0" radius={[0, 4, 4, 0]} maxBarSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function MemberProgressChart({ data }: { data: { full_name: string; progress: number }[] }) {
  if (!data.length) return <ChartEmpty message="No assigned work yet" />;
  return (
    <ResponsiveContainer width="100%" height={Math.max(200, data.length * 34)}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 24, left: 8, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
        <XAxis type="number" domain={[0, 100]} tick={AXIS_STYLE} tickLine={false} axisLine={false} unit="%" />
        <YAxis type="category" dataKey="full_name" width={130} tick={AXIS_STYLE} tickLine={false} axisLine={false} />
        <Tooltip contentStyle={tooltipStyle} formatter={(value: number) => [`${value}%`, 'Progress']} />
        <Bar dataKey="progress" fill="#0ea5e9" radius={[0, 4, 4, 0]} maxBarSize={16} />
      </BarChart>
    </ResponsiveContainer>
  );
}

function ChartEmpty({ message }: { message: string }) {
  return (
    <div className="flex h-[200px] items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400 dark:border-slate-700 dark:text-slate-500">
      {message}
    </div>
  );
}
