import { useEffect, useRef, useState } from 'react';

// Calls `fetcher` now and every `intervalMs`. Keeps the last good data if a refresh fails.
export default function usePoll(fetcher, intervalMs = 20000) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  useEffect(() => {
    let alive = true;
    const run = async () => {
      try {
        const data = await fetcherRef.current();
        if (alive) setState({ data, error: null, loading: false });
      } catch (error) {
        if (alive) setState((prev) => ({ data: prev.data, error, loading: false }));
      }
    };
    run();
    const id = setInterval(run, intervalMs);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [intervalMs]);

  return state;
}
