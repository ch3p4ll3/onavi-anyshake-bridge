# syntax=docker/dockerfile:1
# ONAVI-B -> AnyShake Explorer Protocol v1 (legacy) bridge.
#
# The sensor serial port is NOT baked into the image: pass it with
# `docker run --device` or `devices:` in docker-compose.yml. Output is a TCP
# listener, so no second device is needed. The container user is non-root;
# add the host's serial group (e.g. dialout) with `group_add`.

ARG PYTHON_VERSION=3.13

# --------------------------------------------------------------------------- #
# Build stage: produce a wheel, keep build tooling out of the runtime image
# --------------------------------------------------------------------------- #
FROM python:${PYTHON_VERSION}-slim AS build

WORKDIR /build
COPY pyproject.toml README.md ./
COPY src/ src/

RUN python -m pip wheel --no-cache-dir --wheel-dir /wheels .

# --------------------------------------------------------------------------- #
# Runtime stage
# --------------------------------------------------------------------------- #
FROM python:${PYTHON_VERSION}-slim AS runtime

LABEL org.opencontainers.image.title="onavi-anyshake-bridge" \
      org.opencontainers.image.description="ONAVI-B seismic sensor to AnyShake Explorer v1 serial/TCP bridge" \
      org.opencontainers.image.source="https://github.com/ch3p4ll3/onavi-anyshake-bridge"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install the project wheel plus its dependencies (pyserial, PyYAML). The
# wheel directory also holds nothing else, so --find-links resolves only the
# project; dependencies come from PyPI.
RUN --mount=type=bind,from=build,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir /wheels/onavi_anyshake_bridge-*.whl

# Reference config only; the live config is bind-mounted by compose (or passed
# with --config).
WORKDIR /app
COPY config.example.yml /app/config.example.yml

RUN useradd --system --uid 1000 --no-create-home --shell /usr/sbin/nologin bridge
USER bridge

# TCP output listener (output.transport: tcp, port 0.0.0.0:4001).
EXPOSE 4001

# SIGTERM is handled by the bridge itself (flush + close + final stats line).
STOPSIGNAL SIGTERM
ENTRYPOINT ["onavi-anyshake-bridge"]
CMD ["--config", "/app/config/config.yml"]