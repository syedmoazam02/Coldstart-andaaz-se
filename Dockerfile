FROM node:22-bookworm-slim AS frontend
WORKDIR /app
COPY samples.json ./samples.json
COPY frontend/package.json frontend/package-lock.json ./frontend/
WORKDIR /app/frontend
RUN npm ci
COPY frontend/ ./
ENV ANDAAZ_STATIC_EXPORT=1
ENV NEXT_PUBLIC_SAME_ORIGIN=1
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/main.py ./backend/main.py
COPY samples.json ./samples.json
COPY --from=frontend /app/frontend/out ./frontend/out
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8080"]
