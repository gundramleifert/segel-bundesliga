/** The access token of the running session.
 *
 * Deliberately a module, not a React context: the API client isn't part of the component
 * tree and shouldn't become one.
 */
const STORAGE_KEY = "sbl.token";

// Storage can be blocked (private window, site data disabled): then nobody is signed in
// on load, and a sign-in holds until reload rather than taking the whole app down.
let token: string | null = (() => {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
})();
const listeners = new Set<() => void>();
// Whether the last token was dropped because the server refused it — what the sign-in page
// tells a reader whose session expired (F.13). A new token forgets it.
let refused = false;

export function getToken(): string | null {
  return token;
}

/** Listeners hear only a change: the same token set again is no new person. */
export function setToken(next: string | null): void {
  if (next === token) return;
  token = next;
  if (next) refused = false;
  try {
    if (next) localStorage.setItem(STORAGE_KEY, next);
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Not remembered; holds until reload.
  }
  listeners.forEach((fn) => fn());
}

export function onTokenChange(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** Drops a token the server answered 401 to, remembering why. */
export function dropRefusedToken(): void {
  refused = true;
  setToken(null);
}

/** The session ended because the server refused its token, and nobody signed in since. */
export function tokenRefused(): boolean {
  return refused && token === null;
}
