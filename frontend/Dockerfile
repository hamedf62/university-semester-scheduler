FROM node:22-alpine AS build
WORKDIR /app
# pnpm-lock.yaml is the maintained lockfile; package-lock.json is stale and
# `npm ci` refuses it. Install pnpm and use the frozen lockfile instead.
RUN npm install -g pnpm@10
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm run build

FROM nginx:stable-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
USER nginx
EXPOSE 8080
ENTRYPOINT ["nginx"]
CMD ["-g", "daemon off;"]
