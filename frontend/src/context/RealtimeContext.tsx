import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';

type Listener = (event: string, data: Record<string, unknown>) => void;

interface RealtimeContextValue {
  connected: boolean;
  subscribe: (listener: Listener) => () => void;
  lastEventAt: number | null;
}

const RealtimeContext = createContext<RealtimeContextValue | undefined>(undefined);

const TOASTED_EVENTS = new Set(['notification']);

/**
 * Single WebSocket connection per session. Pages subscribe to events and refetch
 * the slices of data they own; notifications are surfaced as toasts globally.
 */
export function RealtimeProvider({ children }: { children: ReactNode }) {
  const { token, user } = useAuth();
  const { toast } = useToast();
  const [connected, setConnected] = useState(false);
  const [lastEventAt, setLastEventAt] = useState<number | null>(null);
  const listeners = useRef(new Set<Listener>());
  const socketRef = useRef<WebSocket | null>(null);
  const retryRef = useRef<number>(0);
  const closedByUs = useRef(false);

  const subscribe = useCallback((listener: Listener) => {
    listeners.current.add(listener);
    return () => listeners.current.delete(listener);
  }, []);

  useEffect(() => {
    if (!token || !user) {
      setConnected(false);
      return;
    }

    closedByUs.current = false;
    let heartbeat: number | undefined;

    const connect = () => {
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = `${protocol}//${window.location.host}/ws?token=${encodeURIComponent(token)}`;
      let socket: WebSocket;
      try {
        socket = new WebSocket(url);
      } catch {
        return;
      }
      socketRef.current = socket;

      socket.onopen = () => {
        setConnected(true);
        retryRef.current = 0;
        heartbeat = window.setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ action: 'ping' }));
        }, 25_000);
      };

      socket.onmessage = (message) => {
        let payload: any;
        try {
          payload = JSON.parse(message.data);
        } catch {
          return;
        }
        const event: string = payload.event;
        const data: Record<string, unknown> = payload.data ?? {};
        setLastEventAt(Date.now());
        if (TOASTED_EVENTS.has(event)) {
          toast('info', String(data.title ?? 'New activity'), String(data.message ?? ''));
        }
        listeners.current.forEach((listener) => {
          try {
            listener(event, data);
          } catch {
            /* a broken subscriber must not break the stream */
          }
        });
      };

      socket.onclose = () => {
        window.clearInterval(heartbeat);
        setConnected(false);
        if (closedByUs.current) return;
        retryRef.current = Math.min(retryRef.current + 1, 6);
        window.setTimeout(connect, 1000 * retryRef.current);
      };

      socket.onerror = () => socket.close();
    };

    connect();

    return () => {
      closedByUs.current = true;
      window.clearInterval(heartbeat);
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [token, user, toast]);

  const value = useMemo(() => ({ connected, subscribe, lastEventAt }), [connected, subscribe, lastEventAt]);
  return <RealtimeContext.Provider value={value}>{children}</RealtimeContext.Provider>;
}

export function useRealtime(): RealtimeContextValue {
  const context = useContext(RealtimeContext);
  if (!context) throw new Error('useRealtime must be used inside RealtimeProvider');
  return context;
}

/** Re-run `callback` whenever a realtime event whose name starts with one of the prefixes arrives. */
export function useRealtimeRefresh(prefixes: string[], callback: () => void, enabled = true) {
  const { subscribe } = useRealtime();
  const callbackRef = useRef(callback);
  callbackRef.current = callback;

  useEffect(() => {
    if (!enabled) return;
    return subscribe((event) => {
      if (prefixes.some((prefix) => event.startsWith(prefix))) callbackRef.current();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subscribe, enabled, prefixes.join('|')]);
}
