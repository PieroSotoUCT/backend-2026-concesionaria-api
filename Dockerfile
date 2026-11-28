FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt requirements-linux.lock ./
RUN pip install --no-cache-dir -c requirements-linux.lock -r requirements.txt && useradd --create-home api
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
USER api
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
