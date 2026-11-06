FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
EXPOSE 8000
# exec — чтобы uvicorn стал PID 1 (важно для py-spy)
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1"]