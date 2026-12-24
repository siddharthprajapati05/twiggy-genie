FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0
WORKDIR /srv
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && useradd -m twiggy && chown twiggy /srv
COPY app/ ./app/
COPY scripts/official_data.py ./scripts/official_data.py
RUN python scripts/official_data.py && chown -R twiggy:twiggy twiggy_genie_v1
COPY --from=ui /ui/dist ./web/dist
USER twiggy
EXPOSE 8000
CMD ["python","-m","app"]
