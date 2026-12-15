FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV PYTHONUNBUFFERED=1 SPARK_LOCAL_IP=127.0.0.1 MPLCONFIGDIR=/tmp/matplotlib
COPY requirements-lock.txt ./
RUN pip install --no-cache-dir -r requirements-lock.txt
COPY pyproject.toml README.md ./
COPY src ./src
COPY configs ./configs
COPY scripts ./scripts
COPY evaluations ./evaluations
RUN pip install --no-cache-dir --no-deps . \
    && useradd --uid 10001 --create-home taxi \
    && mkdir -p data/raw data/processed data/demo reports/demo .spark-local \
    && chown -R taxi:taxi /app
USER taxi
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python scripts/healthcheck.py
CMD ["uvicorn", "taxi_data_agent.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
