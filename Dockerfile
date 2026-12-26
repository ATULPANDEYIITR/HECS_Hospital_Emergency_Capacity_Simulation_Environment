FROM python:3.12-slim-bookworm AS builder

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install -y --no-install-recommends cmake g++ make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
COPY . .
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DHECS_BUILD_TESTS=OFF \
    && cmake --build build --config Release --parallel 2


FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HECS_SIMULATOR=/usr/local/bin/hecs_sim \
    PYTHONPATH=/opt/hecs/app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 hecs \
    && useradd --system --uid 10001 --gid hecs --home-dir /nonexistent --shell /usr/sbin/nologin hecs

COPY --from=builder /src/build/hecs_sim /usr/local/bin/hecs_sim
COPY --chown=root:root app/ /opt/hecs/app/
COPY --chown=root:root requirements.txt /opt/hecs/requirements.txt
RUN pip install --no-cache-dir --requirement /opt/hecs/requirements.txt \
    && chmod 0755 /usr/local/bin/hecs_sim /opt/hecs/app/multiuser_server.py

WORKDIR /opt/hecs
USER 10001:10001
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=3).read()" || exit 1

CMD ["python", "/opt/hecs/app/multiuser_server.py", "--binary", "/usr/local/bin/hecs_sim", "--host", "0.0.0.0", "--port", "8080"]
