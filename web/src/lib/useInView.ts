import { useEffect, useState, type RefObject } from "react";

/** Whether any of the element is on screen (or within `rootMargin` of it). With `once`, it
 *  stays `true` after the first time — for work that should start only when something is
 *  about to be seen, and then keep its result (the footer's next acts, REVIEW_2027-01 L.9). */
export function useInView(
  ref: RefObject<HTMLElement | null>,
  { once = false, rootMargin = "0px" }: { once?: boolean; rootMargin?: string } = {},
): boolean {
  const [inView, setInView] = useState(false);
  const done = once && inView;
  useEffect(() => {
    if (!ref.current || done) return;
    const observer = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), { rootMargin });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [ref, rootMargin, done]);
  return inView;
}
