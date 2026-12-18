import { useCallback, useRef } from "react";

/**
 * Runs an async action at most once at a time. A double click, or a second click before the
 * screen re-renders, is ignored instead of sending the request twice. The server also guards
 * against duplicates; this keeps the UI from showing a stray error for the second call.
 */
export function useSingleFlight() {
  const busy = useRef(false);
  return useCallback((fn: () => Promise<unknown>) => {
    if (busy.current) return;
    busy.current = true;
    fn()
      .catch(() => undefined) // errors are shown by the mutation's own error state
      .finally(() => {
        busy.current = false;
      });
  }, []);
}
