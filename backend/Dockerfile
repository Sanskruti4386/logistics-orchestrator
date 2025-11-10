# ---- base runtime ----
FROM python:3.11-slim

# Avoid interactive prompts & reduce image size
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps (optional, but good for SSL/requests)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl && \
    rm -rf /var/lib/apt/lists/*

# Copy and install deps
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app
COPY backend /app

# If you need websockets, make sure uvicorn[standard] is in requirements
# EXPOSE is documentation; Compose maps ports anyway
EXPOSE 8000

# Pass runtime env via docker run -e or compose
ENV PORT=8000

# Start API
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
