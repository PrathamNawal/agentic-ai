# One container: builds the Next.js app to static files, then serves them and the API from FastAPI.
FROM node:22-slim AS web
WORKDIR /w
COPY package.json package-lock.json ./
RUN npm ci
COPY app ./app
COPY components ./components
COPY lib ./lib
COPY next.config.mjs postcss.config.mjs tsconfig.json ./
RUN STATIC_EXPORT=1 npm run build

FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt uvicorn
COPY content_studio ./content_studio
COPY server ./server
COPY harness ./harness
COPY --from=web /w/out ./out
EXPOSE 10000
CMD ["sh", "-c", "uvicorn server.main:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers --forwarded-allow-ips='*'"]
