import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { notificationsApi } from '@/services';
import { useAuth } from '@/context/AuthContext';
import { useRealtime } from '@/context/RealtimeContext';
import type { AppNotification } from '@/types';

interface NotificationsContextValue {
  unread: number;
  recent: AppNotification[];
  refresh: () => Promise<void>;
  markRead: (id: string) => Promise<void>;
  markAllRead: () => Promise<void>;
}

const NotificationsContext = createContext<NotificationsContextValue | undefined>(undefined);

export function NotificationsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const { subscribe } = useRealtime();
  const [unread, setUnread] = useState(0);
  const [recent, setRecent] = useState<AppNotification[]>([]);

  const refresh = useCallback(async () => {
    if (!user) return;
    try {
      const [count, page] = await Promise.all([
        notificationsApi.unreadCount(),
        notificationsApi.list({ page: 1, page_size: 6 }),
      ]);
      setUnread(count.unread);
      setRecent(page.items);
    } catch {
      /* silent: the bell simply shows the last known count */
    }
  }, [user]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    return subscribe((event) => {
      if (event === 'notification' || event === 'notifications:refresh') void refresh();
    });
  }, [subscribe, refresh]);

  const markRead = useCallback(async (id: string) => {
    await notificationsApi.markRead(id);
    setUnread((current) => Math.max(0, current - 1));
    setRecent((current) => current.map((item) => (item.id === id ? { ...item, is_read: true } : item)));
  }, []);

  const markAllRead = useCallback(async () => {
    await notificationsApi.markAllRead();
    setUnread(0);
    setRecent((current) => current.map((item) => ({ ...item, is_read: true })));
  }, []);

  const value = useMemo(
    () => ({ unread, recent, refresh, markRead, markAllRead }),
    [unread, recent, refresh, markRead, markAllRead],
  );
  return <NotificationsContext.Provider value={value}>{children}</NotificationsContext.Provider>;
}

export function useNotifications(): NotificationsContextValue {
  const context = useContext(NotificationsContext);
  if (!context) throw new Error('useNotifications must be used inside NotificationsProvider');
  return context;
}
