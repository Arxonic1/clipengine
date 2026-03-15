import { useEffect, useRef, useCallback } from "react";

/**
 * Polls a function at a fixed interval. Stops when shouldStop returns true.
 */
export function usePolling(
  callback: () => Promise<void>,
  intervalMs: number,
  enabled: boolean
) {
  const savedCallback = useRef(callback);
  savedCallback.current = callback;

  useEffect(() => {
    if (!enabled) return;

    const tick = () => savedCallback.current();
    const id = setInterval(tick, intervalMs);
    return () => clearInterval(id);
  }, [intervalMs, enabled]);
}
