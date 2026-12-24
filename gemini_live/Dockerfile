FROM alpine:3.22
RUN apk add --no-cache python3 py3-aiohttp tzdata
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY servidor.py /app/
COPY web /app/web
CMD ["python3", "/app/servidor.py"]
