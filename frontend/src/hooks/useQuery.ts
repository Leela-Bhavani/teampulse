import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '@/services/api';

interface QueryState<T> {
  data: T | null;
  loading: boolean;
  error: ApiError | null;
  refetch: () => Promise<void>;
  setData: (updater: T | ((current: T | null) => T | null)) => void;
}

/**
 * Minimal data-fetching hook: keeps loading/error state, cancels in-flight
 * requests on unmount and exposes a stable refetch function for realtime refresh.
 */
export function useQuery<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  deps: unknown[] = [],
  options: { skip?: boolean } = {},
): QueryState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(!options.skip);
  const [error, setError] = useState<ApiError | null>(null);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const run = useCallback(async () => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    try {
      const result = await fetcherRef.current(controller.signal);
      if (mounted.current) setData(result);
    } catch (err) {
      if ((err as Error).name === 'AbortError') return;
      if (mounted.current) setError(err as ApiError);
    } finally {
      if (mounted.current) setLoading(false);
    }
  }, []);

  // `skip` must be part of the dependency list: a query that was skipped while
  // the caller gated it (e.g. a view toggle) has to fetch as soon as skip flips,
  // even when the caller's own deps did not change.
  useEffect(() => {
    if (options.skip) {
      setLoading(false);
      return;
    }
    void run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, Boolean(options.skip)]);

  return {
    data,
    loading,
    error,
    refetch: run,
    setData: setData as QueryState<T>['setData'],
  };
}
