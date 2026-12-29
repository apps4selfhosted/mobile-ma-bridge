# Ein Image für beide Wege: Docker/Compose (Umgebungsvariablen) und
# Home-Assistant-App (Optionen aus /data/options.json, liest bridge.py selbst).
# Das Basis-Image steht fest hier: Der Supervisor wertet build.yaml nicht mehr aus
# und reicht als BUILD_FROM sein eigenes Basis-Image ohne Python herein (27.11.2026).
FROM python:3.12-alpine

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bridge.py activity.py alarms.py ha_language.py lifetime.py panel.py panel_text.py presence.py ./
COPY www ./www

VOLUME ["/data"]
EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/healthz', timeout=4)"

CMD ["python3", "bridge.py"]
