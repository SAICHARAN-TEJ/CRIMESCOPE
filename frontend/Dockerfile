# ── Build stage ───────────────────────────────────────────────────────
FROM node:22-alpine AS builder
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Customers run the app, not the product website.
ENV VITE_SITE=off
RUN npm run build

# ── Runtime stage ─────────────────────────────────────────────────────
FROM nginx:1.28-alpine
ENV NGINX_ENVSUBST_FILTER=^(STORAGE_ORIGIN|REAL_IP_FROM)$ STORAGE_ORIGIN=http://localhost:9000 REAL_IP_FROM=127.0.0.1
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=builder /build/dist /usr/share/nginx/html
EXPOSE 80
