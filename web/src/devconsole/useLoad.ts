import { useCallback, useEffect, useState } from 'react';
import type { Reply } from './api';
import type { Via } from './types';

/** Load once (and again on `reload`), keeping the error as a plain sentence. */
export function useLoad<T>(load: () => Promise<Reply<T>>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [via, setVia] = useState<Via | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    setLoading(true);
    load()
      .then((reply) => {
        if (!live) return;
        setData(reply.data);
        setVia(reply.via);
        setError(null);
      })
      .catch((err: unknown) => {
        if (live) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { data, via, error, loading, reload };
}
