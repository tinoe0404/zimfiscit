FROM node:22-alpine AS base
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

ENTRYPOINT ["sh", "-c", "export DASHBOARD_BFF_SECRET=\"${DASHBOARD_BFF_SECRET:-local-dev-bff-secret-change-me-32bytes}\" DASHBOARD_SESSION_SECRET=\"${DASHBOARD_SESSION_SECRET:-local-dev-session-secret-change-me-32b}\"; exec \"$@\"", "--"]

FROM base AS dev
ENV NODE_ENV=development
EXPOSE 3000
CMD ["npm", "run", "dev", "--", "--hostname", "0.0.0.0", "--port", "3000"]

FROM base AS prod
ENV NODE_ENV=production
RUN npm run build
EXPOSE 3000
CMD ["npm", "run", "start", "--", "--hostname", "0.0.0.0", "--port", "3000"]
