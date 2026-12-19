FROM node:22-alpine AS build
RUN apk add --no-cache libc6-compat
WORKDIR /web
COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY . .
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_BASE_PATH=""
ARG NEXT_PUBLIC_PLATFORM_LOGIN=""
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_BASE_PATH=$NEXT_BASE_PATH NEXT_PUBLIC_PLATFORM_LOGIN=$NEXT_PUBLIC_PLATFORM_LOGIN NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine
WORKDIR /web
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build /web/.next/standalone ./
COPY --from=build /web/.next/static ./.next/static
COPY --from=build /web/public ./public
EXPOSE 3000
CMD ["node", "server.js"]
