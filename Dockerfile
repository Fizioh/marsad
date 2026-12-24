# Marsad image: the MCP server (default) and the HTTP API (entrypoint marsad-api).
#
#   docker compose up -d --wait   # PostGIS, MCP on http://127.0.0.1:8000/mcp, API on :8080
#
# No secret is baked in: database settings come from the environment at run time.

# --- build: install marsad and its dependencies into a virtual environment ---------------
FROM python:3.13-slim AS build

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /src
# Dependencies first, so editing the code does not reinstall them.
# Behind a TLS-intercepting proxy, pass its CA bundle as a build secret (it is not kept in
# the image): docker build --secret id=pip_cert,src=/path/to/ca.pem .
COPY pyproject.toml README.md LICENSE ./
RUN --mount=type=secret,id=pip_cert,required=false \
    if [ -s /run/secrets/pip_cert ]; then export PIP_CERT=/run/secrets/pip_cert; fi \
    && mkdir -p src/marsad && echo '__version__ = "0"' > src/marsad/__init__.py \
    && pip install ".[api]" \
    && pip uninstall --yes marsad
COPY src ./src
RUN --mount=type=secret,id=pip_cert,required=false \
    if [ -s /run/secrets/pip_cert ]; then export PIP_CERT=/run/secrets/pip_cert; fi \
    && pip install --no-deps .

# --- runtime: the virtual environment only, run as an unprivileged user -----------------
FROM python:3.13-slim AS runtime

LABEL org.opencontainers.image.title="marsad" \
      org.opencontainers.image.description="MCP server and HTTP API: satellite passes, depth and maritime zones" \
      org.opencontainers.image.source="https://github.com/Fizioh/marsad" \
      org.opencontainers.image.licenses="Apache-2.0" \
      io.modelcontextprotocol.server.name="io.github.Fizioh/marsad"

RUN groupadd --system --gid 10001 marsad \
    && useradd --system --uid 10001 --gid marsad --home-dir /home/marsad --create-home \
       --shell /usr/sbin/nologin marsad \
    && mkdir -p /var/lib/marsad \
    && chown marsad:marsad /var/lib/marsad

COPY --from=build /opt/venv /opt/venv

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # Cache of CelesTrak orbital elements.
    MARSAD_DATA_DIR=/var/lib/marsad

USER marsad
WORKDIR /var/lib/marsad
EXPOSE 8000

# Passes the check once the HTTP port accepts connections.
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8000), 2).close()"]

ENTRYPOINT ["marsad-mcp"]
CMD ["--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8000"]
