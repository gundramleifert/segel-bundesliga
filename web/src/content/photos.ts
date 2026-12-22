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
