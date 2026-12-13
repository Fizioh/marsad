# The map, built and served by Caddy, which also proxies the API and the MCP server
# (see deploy/Caddyfile and docker-compose.prod.yml).
FROM node:22-bookworm-slim AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Same origin as the API: the map calls /v1/... on the host that served it.
ENV VITE_MARSAD_API_URL=""
RUN npm run build

FROM caddy:2.10-alpine
COPY --from=build /web/dist /srv
COPY Caddyfile /etc/caddy/Caddyfile
