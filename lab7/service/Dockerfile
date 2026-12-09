FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app_memory.py .
COPY app_db.py .
CMD ["python", "app_db.py"]