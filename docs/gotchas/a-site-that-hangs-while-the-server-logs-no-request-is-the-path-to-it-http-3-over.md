# A site that "hangs" while the server logs no request is the path to it (HTTP/3 over UDP), not the database

**Symptom** — The site loads "forever" for the user; staging and production both. F5
sometimes helps. Server load is low, the database has no active query.

**Cause** — The browser tried HTTP/3 (QUIC over UDP 443); packets were dropped between the
user's network and the server (Caddy logged many aborted h3 connections, small UDP
buffers), and the browser waited before falling back. I first checked the database, then
the API — neither was involved; the decisive check was that the API log showed **no
request at all** during the user's attempt.

**Rule** — For "it hangs", first look whether the request reaches Caddy/the API
(`journalctl -u caddy`, API access log) at the moment the user tries. No request → client
or transport (HTTP/3, VPN, cache); HTTP/3 is now off (`docs/deploy-server.md`), so suspect
it again only if someone turns it back on. Requests present and slow within minutes of a
staging deploy → check whether its journeys are still walking (they enter results and
every open act page refetches; before PR #101 that meant every league) before touching
anything, and do not ask anyone to test staging until they are done.

**Evidence** — `docs/deploy-server.md` ("HTTP/3 is off", 2026-12-30); session 2026-12-29/30.

**Seen** — 2026-12-30.
