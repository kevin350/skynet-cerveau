FROM ghcr.io/home-assistant/base-python:3.14-alpine3.24

RUN apk add --no-cache tzdata

COPY cerveau /app

CMD ["python3", "-u", "/app/main.py"]
