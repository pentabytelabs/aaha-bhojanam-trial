import { useCallback, useEffect, useRef, useState } from "react";

export function usePoll(fetcher, ms = 5000, key = "") {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const ref = useRef(fetcher);
  ref.current = fetcher;
  const load = useCallback(async () => {
    try {
      setData(await ref.current());
      setError(null);
    } catch (e) {
      setError(e);
    }
  }, []);
  useEffect(() => {
    load();
    if (!ms) return undefined;
    const id = setInterval(() => {
      if (!document.hidden) load();
    }, ms);
    return () => clearInterval(id);
  }, [load, ms, key]);
  return { data, error, reload: load, setData };
}
