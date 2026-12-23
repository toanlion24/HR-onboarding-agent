FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
COPY requirements-semantic.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-semantic.txt

COPY app ./app
COPY scripts ./scripts
COPY tests/fixtures ./tests/fixtures
COPY data/documents ./data/documents

EXPOSE 8060

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8060"]

