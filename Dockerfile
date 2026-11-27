# syntax=docker/dockerfile:1
# ONAVI-B -> AnyShake Explorer Protocol v1 (legacy) bridge.
#
# The sensor serial port is NOT baked into the image: pass it in with
# `docker run --device` or `devices:` in docker-compose.yml. Output is a TCP
# listener, so no second device is needed. The container user is non-root;
# add the host's serial group (e.g. dialout) with `group_add`.

# --------------------------------------------------------------------------- #
# Build stage: produce a wheel, keep the compiler/build tooling out of runtime
# --------------------------------------------------------------------------- #
FROM python:3.10-slim AS build

WORKDIR /build
COPY pyproject.toml README.md ./
COPY src/ src/

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip wheel --no-deps --wheel-dir /wheels .

# --------------------------------------------------------------------------- #
# Runtime stage
# --------------------------------------------------------------------------- #
FROM python:3.10-slim AS runtime

LABEL org.opencontainers.image.title="onavi-anyshake-bridge" \
      org.opencontainers.image.description="ONAVI-B seismic sensor to AnyShake Explorer v1 serial/TCP bridge" \
      org.opencontainers.image.source="https://github.com/onavi/onavi-anyshake-bridge"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY --from=build /wheels/ /tmp/wheels/
RUN python -m pip install --no-cache-dir /tmp/wheels/*.whl \
    && rm -rf /tmp/wheels

# The example config is useful for reference; the live config is bind-mounted
# by compose (or passed with --config).
COPY config.example.yml /app/config.example.yml

# The bridge streams v1 packets directly over TCP (output.transport: tcp),
# so no pty or relay helper is needed inside the image.

RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin bridge \
    && chown -R bridge:bridge /app

USER bridge
WORKDIR /app

# SIGTERM is handled by the bridge itself (flush + close + final stats line).
ENTRYPOINT ["onavi-anyshake-bridge"]
CMD ["--config", "/app/config.yml"]
