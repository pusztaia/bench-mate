FROM python:3.14-slim

# the pages' JS engines for the Telegram bot (js_engines.py): Debian's Node.js, no npm, no node_modules
RUN apt-get update && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -g 1000 diag \
    && useradd -u 1000 -g diag -M -s /usr/sbin/nologin diag

WORKDIR /app
COPY . .
# the code belongs to root: a hijacked request handler cannot rewrite it; only data/ (the stack mounts it) is the app's own
RUN mkdir -p data && chown diag:diag data

USER diag
EXPOSE 8765 8764

# the app answers on localhost whatever the network limit says; a dead server shows as unhealthy in podman ps
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s CMD ["python3", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8765/api/status', timeout=4)"]

# the log lines carry the time they happen (podman logs -t): without this the container's output is buffered and many lines share one stamp
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

ENTRYPOINT ["python3", "backend/server.py", "--bind", "0.0.0.0", "--port", "8765"]
