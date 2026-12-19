# Interface web (B6) : construction statique par Vite, servie par nginx.
# Avant la construction : python ui/demo/scenarios.py (scénarios synthétiques de la démonstration).

# 1. Dépendances d'abord : couche en cache tant que package-lock.json ne change pas
FROM node:22-alpine AS construction
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# 2. Code ensuite, puis construction statique
COPY . .
RUN npm run build

# 3. Image finale légère : nginx + fichiers statiques
FROM nginx:1.27-alpine
ENV API_URL=http://api:8000
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=construction /app/dist /usr/share/nginx/html
EXPOSE 80
