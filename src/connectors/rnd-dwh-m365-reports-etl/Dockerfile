FROM python:3.11-slim

WORKDIR /app

# Copy core library (shared across all ETLs)
COPY core /app/core

# Copy service files
COPY rnd-dwh-m365-reports-etl/requirements.txt /app/requirements.txt
COPY rnd-dwh-m365-reports-etl/etl /app/etl

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Create data directory and non-root user
RUN mkdir -p /app/data /app/logs && \
    useradd -m -u 1000 etl && \
    chown -R etl:etl /app

USER etl

ENTRYPOINT ["python", "-m", "etl.cli"]
CMD ["sync", "--period", "D7"]
