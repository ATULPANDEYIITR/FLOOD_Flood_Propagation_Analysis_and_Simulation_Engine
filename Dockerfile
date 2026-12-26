# Build the numerical engine in a compiler image, then ship only the binary
# and the Python web application in the runtime image.
FROM python:3.12-slim-bookworm AS engine-build

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /src

RUN apt-get update \
    && apt-get install -y --no-install-recommends cmake g++ make \
    && rm -rf /var/lib/apt/lists/*

COPY CMakeLists.txt ./
COPY include ./include
COPY src ./src
COPY main.cpp ./

RUN cmake -S . -B build \
      -DBUILD_TESTING=OFF \
      -DCMAKE_BUILD_TYPE=Release \
    && cmake --build build --config Release --parallel 2

FROM python:3.12-slim-bookworm AS runtime

RUN apt-get update \\
    && apt-get install -y --no-install-recommends libstdc++6 \\
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FLOOD_SIMULATOR_BIN=/app/bin/flood_simulator \
    FLOOD_DATA_DIR=/app/data

WORKDIR /app

COPY requirements-app.txt ./
RUN python -m pip install --no-cache-dir --requirement requirements-app.txt

RUN groupadd --gid 10001 flood \
    && useradd --uid 10001 --gid flood --create-home --shell /usr/sbin/nologin flood \
    && mkdir -p /app/bin /app/data \
    && chown -R 10001:10001 /app

COPY --from=engine-build --chown=10001:10001 /src/build/flood_simulator /app/bin/flood_simulator
COPY --from=engine-build --chown=10001:10001 /src/CMakeLists.txt /app/CMakeLists.txt
COPY --chown=10001:10001 app /app/app

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/healthz', timeout=3).read()" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--limit-concurrency", "16", "--timeout-keep-alive", "5", "--timeout-graceful-shutdown", "15"]
