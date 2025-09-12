# Simple Dockerfile for development without Poetry
FROM python:3.12-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    libpq-dev \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies directly
RUN pip install \
    fastapi==0.115.0 \
    uvicorn[standard]==0.32.0 \
    sqlalchemy==2.0.36 \
    alembic==1.14.0 \
    psycopg[binary]==3.2.3 \
    pydantic-settings==2.6.1 \
    python-dotenv==1.0.1 \
    passlib[bcrypt]==1.7.4 \
    python-jose[cryptography]==3.3.0 \
    apscheduler==3.10.4 \
    prometheus-client==0.21.1

# Create non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser

WORKDIR /app

# Copy application code
COPY apps/api/app ./app
COPY apps/api/alembic ./alembic
COPY apps/api/alembic.ini ./

# Change ownership
RUN chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# Run the application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]