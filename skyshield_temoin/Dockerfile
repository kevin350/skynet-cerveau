FROM python:3.14-alpine
RUN apk add --no-cache stunnel
COPY temoin.py /temoin.py
CMD ["python3", "-u", "/temoin.py"]
