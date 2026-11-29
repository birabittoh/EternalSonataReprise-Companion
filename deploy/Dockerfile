# Builds recomp-companion (server + PWA) with this repo's brand folder.
# Context: ext/recomp-companion. Named context "brand": ../brand (see compose).
FROM node:22-slim AS pwa
WORKDIR /src/pwa
COPY pwa/package.json pwa/package-lock.json ./
RUN npm ci
COPY pwa/ ./
COPY --from=brand / /brand
RUN RCOMP_BRAND_DIR=/brand npm run build

FROM node:22-slim AS server
WORKDIR /src/server
COPY server/package.json server/package-lock.json ./
RUN npm ci
COPY server/ ./
RUN npm run build && npm prune --omit=dev

FROM node:22-slim
ENV NODE_ENV=production \
    RCOMP_PWA_DIR=/app/pwa \
    RCOMP_PACKS_DIR=/packs \
    RCOMP_DATA_DIR=/data \
    RCOMP_PORT=8787
WORKDIR /app/server
COPY --from=server /src/server/node_modules ./node_modules
COPY --from=server /src/server/dist ./dist
COPY --from=server /src/server/package.json ./
COPY --from=pwa /src/pwa/dist /app/pwa
VOLUME ["/data"]
EXPOSE 8787
USER node
CMD ["node", "dist/src/main.js"]
