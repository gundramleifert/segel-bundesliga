"""What is on ice, and why — for the tests of features the association does not pursue now.

**The on-the-water part is on ice since 2026-12-01** (docs/decisions.md § On ice): running
races from a screen (Stories WL-1, WL-3) and everything that tracks boats on the water — the
map, course, passings, live rank, the phone as tracker (L-1…L-4). SAP Sailing does that part
for the league (Story WL-5, VA-15); the site takes the results from there. The code stays as
it is, so the work can be taken up again; its tests are skipped rather than deleted, and come
back by removing ``pytestmark = ON_ICE`` from a module. Result entry (WL-2), penalties
(WL-4), live results for visitors (B-5) and the imports are not on ice — they serve events
scored without SAP, and the results SAP sends.
"""

import pytest

ON_ICE = pytest.mark.skip(
    reason="on ice since 2026-12-01: the on-the-water part comes from SAP Sailing "
    "(docs/decisions.md § On ice)"
)
