import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bell, Check, LogOut, Menu, Moon, Sun, UserRound, Wifi, WifiOff } from 'lucide-react';
import { Avatar, Badge, Button } from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { useTheme } from '@/context/ThemeContext';
import { useNotifications } from '@/context/NotificationsContext';
import { useRealtime } from '@/context/RealtimeContext';
import { ROLE_LABEL } from '@/utils/constants';
import { timeAgo } from '@/utils/format';

export function Topbar({ onToggleSidebar }: { onToggleSidebar: () => void }) {
  const { user, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const { unread, recent, markAllRead, markRead } = useNotifications();
  const { connected } = useRealtime();
  const [openNotifications, setOpenNotifications] = useState(false);
  const [openMenu, setOpenMenu] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpenNotifications(false);
        setOpenMenu(false);
      }
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/90 px-3 backdrop-blur sm:px-5 dark:border-slate-800 dark:bg-slate-950/90">
      <button
        type="button"
        onClick={onToggleSidebar}
        className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden dark:hover:bg-slate-800"
        aria-label="Open navigation"
      >
        <Menu className="h-5 w-5" />
      </button>

      <div className="hidden items-center gap-2 text-xs text-slate-500 sm:flex dark:text-slate-400">
        {connected ? (
          <>
            <Wifi className="h-3.5 w-3.5 text-emerald-500" />
            <span>Live updates connected</span>
          </>
        ) : (
          <>
            <WifiOff className="h-3.5 w-3.5 text-slate-400" />
            <span>Reconnecting…</span>
          </>
        )}
      </div>

      <div className="ml-auto flex items-center gap-1.5" ref={containerRef}>
        <button
          type="button"
          onClick={toggle}
          className="rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
          aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>

        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setOpenNotifications((value) => !value);
              setOpenMenu(false);
            }}
            className="relative rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`}
          >
            <Bell className="h-4 w-4" />
            {unread > 0 ? (
              <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-semibold text-white">
                {unread > 9 ? '9+' : unread}
              </span>
            ) : null}
          </button>
          {openNotifications ? (
            <div className="absolute right-0 mt-2 w-[22rem] animate-fade-in overflow-hidden rounded-xl border border-slate-200 bg-white shadow-pop dark:border-slate-800 dark:bg-slate-900">
              <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5 dark:border-slate-800">
                <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">Notifications</p>
                <button
                  type="button"
                  onClick={() => void markAllRead()}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-brand-600 hover:underline dark:text-brand-300"
                >
                  <Check className="h-3 w-3" /> Mark all read
                </button>
              </div>
              <ul className="max-h-80 divide-y divide-slate-100 overflow-y-auto dark:divide-slate-800">
                {recent.length === 0 ? (
                  <li className="px-4 py-6 text-center text-xs text-slate-500 dark:text-slate-400">You are all caught up.</li>
                ) : (
                  recent.map((item) => (
                    <li key={item.id} className={`px-4 py-3 ${item.is_read ? '' : 'bg-brand-50/50 dark:bg-brand-900/20'}`}>
                      <button
                        type="button"
                        className="w-full text-left"
                        onClick={() => {
                          void markRead(item.id);
                          setOpenNotifications(false);
                          navigate(item.link ?? '/notifications');
                        }}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-xs font-semibold text-slate-800 dark:text-slate-100">{item.title}</p>
                          <span className="shrink-0 text-[10px] text-slate-400">{timeAgo(item.created_at)}</span>
                        </div>
                        <p className="mt-0.5 line-clamp-2 text-[11px] text-slate-500 dark:text-slate-400">{item.message}</p>
                      </button>
                    </li>
                  ))
                )}
              </ul>
              <Link
                to="/notifications"
                onClick={() => setOpenNotifications(false)}
                className="block border-t border-slate-100 px-4 py-2 text-center text-[11px] font-medium text-brand-600 hover:bg-slate-50 dark:border-slate-800 dark:text-brand-300 dark:hover:bg-slate-800"
              >
                View all notifications
              </Link>
            </div>
          ) : null}
        </div>

        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setOpenMenu((value) => !value);
              setOpenNotifications(false);
            }}
            className="flex items-center gap-2 rounded-lg px-1.5 py-1 transition hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Avatar name={user?.full_name} color={user?.avatar_color} size="sm" />
            <div className="hidden text-left sm:block">
              <p className="text-xs font-semibold leading-tight text-slate-800 dark:text-slate-100">{user?.full_name}</p>
              <p className="text-[10px] leading-tight text-slate-500 dark:text-slate-400">
                {user ? ROLE_LABEL[user.role] : ''}
              </p>
            </div>
          </button>
          {openMenu ? (
            <div className="absolute right-0 mt-2 w-56 animate-fade-in overflow-hidden rounded-xl border border-slate-200 bg-white shadow-pop dark:border-slate-800 dark:bg-slate-900">
              <div className="border-b border-slate-100 px-4 py-3 dark:border-slate-800">
                <p className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100">{user?.full_name}</p>
                <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">{user?.email}</p>
                <Badge tone="brand" className="mt-2">
                  {user ? ROLE_LABEL[user.role] : ''}
                </Badge>
              </div>
              <div className="p-1.5">
                <Link
                  to="/profile"
                  onClick={() => setOpenMenu(false)}
                  className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <UserRound className="h-4 w-4" /> Profile & password
                </Link>
                <Button
                  variant="ghost"
                  className="mt-0.5 w-full justify-start text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/40"
                  onClick={() => void logout()}
                  icon={<LogOut className="h-4 w-4" />}
                >
                  Sign out
                </Button>
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </header>
  );
}
