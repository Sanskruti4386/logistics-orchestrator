# ---- build stage ----
FROM node:18-alpine AS build
WORKDIR /app

# Only copy package files first for better caching
COPY frontend/logistics-ui/package*.json ./
RUN npm ci

# Copy source
COPY frontend/logistics-ui ./

# Inject build-time env (optional; or use .env.production in the app)
# Example:
# ARG VITE_API_URL
# ARG VITE_MAPBOX_TOKEN
# ENV VITE_API_URL=$VITE_API_URL
# ENV VITE_MAPBOX_TOKEN=$VITE_MAPBOX_TOKEN

RUN npm run build

# ---- nginx stage ----
FROM nginx:alpine
# Basic SPA nginx config is fine; this serves static files at /
COPY --from=build /app/dist /usr/share/nginx/html
# Optional: add custom nginx.conf if you need proxying/history mode
EXPOSE 80
