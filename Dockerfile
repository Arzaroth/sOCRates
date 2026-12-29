FROM ghcr.io/actions/actions-runner@sha256:c42d2486c3e48af611257202bf1616cceaa916d5b56d5a1c84a5a138d206e84f
USER root
RUN apt-get update && apt-get install -y --no-install-recommends socat curl git openssl unzip util-linux && rm -rf /var/lib/apt/lists/*
USER 1000:1000
WORKDIR /tmp
ENTRYPOINT ["/opt/ocr/service", "worker"]
