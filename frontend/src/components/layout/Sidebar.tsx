import { NavLink } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bell,
  FolderKanban,
  Gauge,
  Github,
  IterationCcw,
  LayoutDashboard,
  ListChecks,
  OctagonAlert,
  Scale,
  ShieldAlert,
  ShieldCheck,
  UserRound,
  Users,
  X,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { useNotifications } from '@/context/NotificationsContext';
import type { Role } from '@/types';

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  roles?: Role[];
}

const NAV: { section: string; items: NavItem[] }[] = [
  {
    section: 'Overview',
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/analytics', label: 'Analytics', icon: BarChart3 },
      { to: '/health', label: 'Project health', icon: Gauge },
    ],
  },
  {
    section: 'Delivery',
    items: [
      { to: '/projects', label: 'Projects', icon: FolderKanban },
      { to: '/teams', label: 'Teams', icon: Users },
      { to: '/tasks', label: 'Tasks', icon: ListChecks },
      { to: '/my-work', label: 'My work', icon: Activity },
      { to: '/blockers', label: 'Blockers', icon: OctagonAlert },
      { to: '/sprints', label: 'Sprints', icon: IterationCcw },
      { to: '/workload', label: 'Workload', icon: Scale },
      { to: '/github', label: 'Code activity', icon: Github },
    ],
  },
  {
    section: 'Workspace',
    items: [
      { to: '/notifications', label: 'Notifications', icon: Bell },
      { to: '/users', label: 'People', icon: ShieldCheck, roles: ['ADMIN'] },
      { to: '/security', label: 'Security log', icon: ShieldAlert, roles: ['ADMIN'] },
      { to: '/profile', label: 'Profile', icon: UserRound },
    ],
  },
];

export function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { user } = useAuth();
  const { unread } = useNotifications();

  const content = (
    <div className="flex h-full flex-col gap-6 overflow-y-auto px-3 py-5">
      <div className="flex items-center justify-between px-2">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-white">
            <svg viewBox="0 0 32 32" className="h-5 w-5" aria-hidden="true">
              <path d="M7 21.5 13 12l5 6.5L21 11l4 10.5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          <div>
            <p className="text-sm font-semibold text-slate-900 dark:text-slate-50">TeamPulse</p>
            <p className="text-[10px] uppercase tracking-wider text-slate-400">Delivery intelligence</p>
          </div>
        </div>
        <button type="button" onClick={onClose} className="rounded p-1 text-slate-400 lg:hidden" aria-label="Close navigation">
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-6">
        {NAV.map((group) => {
          const items = group.items.filter((item) => !item.roles || (user && item.roles.includes(user.role)));
          if (!items.length) return null;
          return (
            <div key={group.section}>
              <p className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                {group.section}
              </p>
              <ul className="space-y-0.5">
                {items.map((item) => (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      onClick={onClose}
                      className={({ isActive }) =>
                        `group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition ${
                          isActive
                            ? 'bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-brand-200'
                            : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100'
                        }`
                      }
                    >
                      <item.icon className="h-4 w-4 shrink-0" />
                      <span className="flex-1 truncate">{item.label}</span>
                      {item.to === '/notifications' && unread > 0 ? (
                        <span className="rounded-full bg-brand-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">{unread}</span>
                      ) : null}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </nav>

      <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-[11px] leading-relaxed text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
        <p className="font-semibold text-slate-700 dark:text-slate-200">Progress is computed server-side</p>
        <p className="mt-1">Weighted task completion, health rules and workload are recalculated on every change.</p>
      </div>

      <p className="mt-3 px-1 text-[10px] tracking-wide text-slate-400 dark:text-slate-600">
        Built by Nalla Leela Bhavani
      </p>
    </div>
  );

  return (
    <>
      <aside className="hidden w-60 shrink-0 border-r border-slate-200 bg-white lg:block dark:border-slate-800 dark:bg-slate-950">
        {content}
      </aside>
      {open ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={onClose} aria-hidden="true" />
          <aside className="relative h-full w-64 animate-slide-in border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-950">
            {content}
          </aside>
        </div>
      ) : null}
    </>
  );
}
