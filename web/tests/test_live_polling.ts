import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { POLL_MILLIS, pollWhileVisible, type Visibility } from "../src/api/useLive";

// REVIEW_2027-01 F.9: the polling fallback rests while the tab is hidden, and catches up once
// when it is shown again.

function fakeDocument() {
  let listener: (() => void) | null = null;
  const doc = {
    visibilityState: "visible" as DocumentVisibilityState,
    addEventListener: (_: "visibilitychange", l: () => void) => (listener = l),
    removeEventListener: () => (listener = null),
  } satisfies Visibility;
  const show = (state: DocumentVisibilityState) => {
    doc.visibilityState = state;
    listener?.();
  };
  return { doc, show, listening: () => listener !== null };
}

describe("the polling fallback", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  test("polls while visible, rests while hidden, catches up once when shown", () => {
    const { doc, show } = fakeDocument();
    const refetch = vi.fn();
    const stop = pollWhileVisible(refetch, doc);

    vi.advanceTimersByTime(POLL_MILLIS * 2);
    expect(refetch).toHaveBeenCalledTimes(2);

    show("hidden");
    vi.advanceTimersByTime(POLL_MILLIS * 5);
    expect(refetch).toHaveBeenCalledTimes(2);

    show("visible");
    expect(refetch).toHaveBeenCalledTimes(3);
    vi.advanceTimersByTime(POLL_MILLIS);
    expect(refetch).toHaveBeenCalledTimes(4);
    stop();
  });

  test("stopping ends the timer and the listener", () => {
    const { doc, listening } = fakeDocument();
    const refetch = vi.fn();
    pollWhileVisible(refetch, doc)();
    vi.advanceTimersByTime(POLL_MILLIS * 3);
    expect(refetch).not.toHaveBeenCalled();
    expect(listening()).toBe(false);
  });
});
