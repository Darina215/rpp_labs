FROM python:3.12-slim
WORKDIR /app

# requirements теперь лежит по пути search_service/requirements.txt
COPY search_service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# код сервиса
COPY search_service/ .

# скрипты (generate_flights.py, load_test.py)
COPY scripts/ ./scripts/

RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1"]