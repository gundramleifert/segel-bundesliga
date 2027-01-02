import { useEffect, useState, type RefObject } from "react";

/** Whether any of the element is on screen (or within `rootMargin` of it).
 *
 *  With `once`, it turns `true` only after the element stayed there `dwell` milliseconds,
 *  and stays `true` — for work that should start only when something is really seen, then
 *  keep its result (the footer's next acts, REVIEW_2027-01 L.9). The dwell matters: while a
 *  page's content is still loading the page is short, and a footer that is on screen for
 *  that moment is not what anyone came to read. */
export function useInView(
  ref: RefObject<HTMLElement | null>,
  { once = false, rootMargin = "0px", dwell = 0 }: { once?: boolean; rootMargin?: string; dwell?: number } = {},
): boolean {
  const [inView, setInView] = useState(false);
  const done = once && inView;
  useEffect(() => {
    if (!ref.current || done) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const observer = new IntersectionObserver(
      ([entry]) => {
        clearTimeout(timer);
        if (!entry.isIntersecting) return setInView(false);
        if (dwell > 0) timer = setTimeout(() => setInView(true), dwell);
        else setInView(true);
      },
      { rootMargin },
    );
    observer.observe(ref.current);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
    };
  }, [ref, rootMargin, dwell, done]);
  return inView;
}
