import { useEffect, useState } from "react";

/** `value` once it has stood still for `ms` — what a search box sends to the server, so
 *  typing a name asks once, not once per letter. */
export function useDebounced<T>(value: T, ms = 250): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), ms);
    return () => window.clearTimeout(timer);
  }, [value, ms]);
  return settled;
}
