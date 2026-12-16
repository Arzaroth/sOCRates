FROM ghcr.io/actions/actions-runner@sha256:759a1d94a15b05941aba5196974ff43fe15b4cbba29b694b35cbc32a1166b232
USER root
RUN apt-get update && apt-get install -y --no-install-recommends socat && rm -rf /var/lib/apt/lists/*
USER 1000:1000
WORKDIR /tmp
ENTRYPOINT ["python3", "-B", "/opt/ocr/worker.py"]
