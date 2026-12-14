FROM python:3.12-slim
WORKDIR /app
COPY aggregator.py .
ENTRYPOINT ["python", "aggregator.py"]
