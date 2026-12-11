FROM python:3.11-slim
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
COPY src /app/src
COPY samples /app/samples
EXPOSE 22110
CMD ["python", "-m", "trimcab", "--state", "/state/cabinets.json", "serve", "--host", "0.0.0.0", "--port", "22110"]
