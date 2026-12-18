FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements-redis.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-redis.txt
COPY backend ./backend
ENV PYTHONPATH=/app/backend
EXPOSE 8000
# On startup the API applies database migrations and seeds the demo data.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
