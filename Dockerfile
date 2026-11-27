# Trabajador sin servidor de RunPod: corre FFmpeg (Ubuntu 24.04, 6.1), Node 22 y faster-whisper sobre los archivos
# que le deja el cliente en el disco de red. La imagen no lleva código ni datos privados: llegan en cada trabajo.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg python3 python3-venv ca-certificates curl xz-utils fontconfig \
 && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://nodejs.org/dist/v22.23.5/node-v22.23.5-linux-x64.tar.xz | tar -xJ -C /opt \
 && ln -s /opt/node-v22.23.5-linux-x64/bin/node /usr/local/bin/node
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir faster-whisper==1.2.1 ctranslate2==4.9.0 numpy==2.5.5 runpod==1.12.0
COPY handler.py /handler.py
CMD ["/opt/venv/bin/python", "-u", "/handler.py"]
