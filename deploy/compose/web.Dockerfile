# The site for the Compose stack: the SPA built with Vite, served by Caddy, which also
# proxies /api to the api service, so the browser stays same-origin.
# Build context: repo root.

FROM node:22.20.0-alpine AS build
RUN npm install -g pnpm@12.16.0
WORKDIR /web
# The dependencies are a layer of their own, built from the lock alone: a change to the
# code reuses it. The pnpm store is a BuildKit cache mount, so a lock change downloads only
# the packages that changed (pnpm copies out of the mount into node_modules).
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN --mount=type=cache,id=sbl-pnpm-store,target=/pnpm/store \
    pnpm install --frozen-lockfile --prod=false --store-dir /pnpm/store
COPY web/ ./
# The role switcher and the other development tools are compiled in or left out at build
# time (web/src/dev/devTools.ts); compose.yaml passes SBL_DEV_LOGIN through here.
ARG VITE_DEV_TOOLS=false
ENV VITE_DEV_TOOLS=${VITE_DEV_TOOLS}
# `vite build`, not `pnpm build` (`tsc -b && vite build`): the type check is check.sh's and
# CI's, run before anything is deployed, and it was ~90 % of the build's time (49 of 54 s).
# The bundle is the same; a syntax error still fails here.
RUN pnpm exec vite build

FROM caddy:2.10.2-alpine
COPY deploy/compose/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /web/dist /srv
