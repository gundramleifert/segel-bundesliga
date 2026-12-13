import { useEffect } from "react";

import { useGetSite } from "../api/generated/sbl";
import type { Site } from "../api/types";

/** What the site is (Story A-16): its name, logo, contact, legal pages and the club whose
 *  site it is — from its settings row (`GET /api/site`), never from the code. The same code
 *  runs the association's site and the clubs' (`docs/club-site-architecture.md`), so
 *  nothing in a component names one of them. Asked once per visit: it changes when the
 *  site's admin saves the settings, not while someone reads. `undefined` while it loads. */
export function useSite(): Site | undefined {
  return useGetSite({ query: { staleTime: Infinity, refetchOnWindowFocus: false } }).data;
}

/** The site onto the document: the browser tab's title, and its accent colour over the
 *  stylesheet's (`index.css`, "colours") — a value from the settings, never a shade in the
 *  code. Once, in `SiteShell`. */
export function useSiteDocument() {
  const site = useSite();
  const name = site?.short_name;
  const accent = site?.accent;
  useEffect(() => {
    if (name) document.title = name;
  }, [name]);
  useEffect(() => {
    const style = document.documentElement.style;
    for (const token of ["--accent", "--focus"]) {
      if (accent) style.setProperty(token, accent);
      else style.removeProperty(token);
    }
  }, [accent]);
}
