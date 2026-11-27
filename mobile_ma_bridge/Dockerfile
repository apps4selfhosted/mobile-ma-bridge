# Ein Image für beide Wege: Docker/Compose (Umgebungsvariablen) und
# Home-Assistant-Add-on (Optionen aus /data/options.json, liest bridge.py selbst).
# Der Supervisor reicht BUILD_FROM aus build.yaml herein; ohne Angabe gilt der Standard.
ARG BUILD_FROM=python:3.12-alpine
FROM ${BUILD_FROM}

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bridge.py .

VOLUME ["/data"]
EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/healthz', timeout=4)"

CMD ["python3", "bridge.py"]
