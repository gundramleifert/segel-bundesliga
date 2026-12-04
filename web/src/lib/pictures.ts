/** A crest or a sailor's photo in the size it is drawn — Story B-23.
 *
 *  The API answers `?w=<px>` on those addresses with a WebP at most that large, rounded up
 *  to one of the sizes it keeps (`app/services/sized.py::EDGES`). A component says how many
 *  CSS pixels it draws; this asks for that and twice that for a sharp screen. Any other
 *  address — a crest hosted elsewhere, a library picture with its own `srcset` — is left
 *  as it is. */

/** The edges the server keeps, as `app/services/sized.py::EDGES`. */
export const SIZED_EDGES = [32, 64, 128, 256, 512] as const;

const SIZED = /^\/api\/(clubs\/\d+\/logo|people\/\d+\/photo)(\?|$)/;

/** The smallest kept edge at least `px` — the largest for anything above. */
export function sizedEdge(px: number): number {
  return SIZED_EDGES.find((edge) => edge >= px) ?? SIZED_EDGES[SIZED_EDGES.length - 1];
}

function withWidth(url: string, px: number): string {
  return `${url}${url.includes("?") ? "&" : "?"}w=${sizedEdge(px)}`;
}

/** `src` and `srcSet` for an `<img>` drawn `px` CSS pixels on its longer edge. */
export function sizedPicture(url: string, px: number): { src: string; srcSet?: string } {
  if (!SIZED.test(url)) return { src: url };
  const one = withWidth(url, px);
  const two = withWidth(url, 2 * px);
  return { src: one, srcSet: one === two ? undefined : `${one} 1x, ${two} 2x` };
}
