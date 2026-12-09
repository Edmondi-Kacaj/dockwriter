FROM node:26-alpine AS build
ARG APP_VERSION=dev
WORKDIR /web
COPY package.json build.mjs ./
COPY src ./src
RUN APP_VERSION=$APP_VERSION npm run build

FROM nginx:1.31-alpine
# target/nginx.conf is rendered by dockwriter before the image is built.
COPY target/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
