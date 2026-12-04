/** A picture with where it comes from — every photo on the site says whose it is. */
export type Photo = {
  src: string;
  alt: string;
  credit: string;
  license: string;
  page: string;
  /** The sizes for `srcset` — the library's (Story R-2), or the site's own two (B-23). */
  srcset?: string;
  /** Chosen as its league's home page picture (Story R-3). */
  backdrop?: boolean;
};

// WebP, at their own size and 480 px high (Story B-23): `<name>.webp`, `<name>-480.webp`.
const own = (file: string, alt: string): Photo => ({
  src: `/media/${file}.webp`,
  srcset: `/media/${file}-480.webp 320w, /media/${file}.webp 683w`,
  alt,
  credit: "Deutsche Segel-Liga e.V.",
  license: "the association's own",
  page: "https://deutsche-segelliga.de/",
});

// From deutsche-segelliga.de — the user's own site, so these are copied, not linked. The
// board's portraits only (decided 2026-10-23): every other picture on the site comes from
// the media library (`useBackdrops`), never from a list in the code.
export const OWN_PHOTOS = {
  chair: own("DSF4018-2", "Peter Weichsel"),
  viceChair: own("DSF3979", "Markus Westerwalbesloh"),
  treasurer: own("DSF4037", "Tom Lukas Voigt"),
} satisfies Record<string, Photo>;
