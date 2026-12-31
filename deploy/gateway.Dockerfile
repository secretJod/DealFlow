# Gateway image (#137): builds the React frontend and serves it with nginx.
# nginx proxies /api, /admin and /static to Django and serves /media read-only.
# The site config (deploy/nginx.conf) is mounted read-only by the production overlay.
# Build context: the repo root (see deploy/docker-compose.prod.yml).

FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Same origin: the browser calls /api/... on dealflow.shares.zrok.io itself.
ENV VITE_API_URL=""
# Google Sign-In client id (public, not a secret). Baked into the bundle at build time: changing it
# needs a new image (new commit, or delete dealflow-gateway:<sha> and redeploy).
ARG VITE_GOOGLE_CLIENT_ID=""
ENV VITE_GOOGLE_CLIENT_ID=$VITE_GOOGLE_CLIENT_ID
RUN npm run build

FROM nginx:1.27-alpine
RUN rm -f /etc/nginx/conf.d/default.conf
COPY --from=web /web/dist /usr/share/nginx/html
EXPOSE 8080
