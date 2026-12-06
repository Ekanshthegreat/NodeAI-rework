# Official Open-RMF Jazzy demo image; the digest pins the simulator and office assets.
FROM ghcr.io/open-rmf/rmf/rmf_demos@sha256:2691e3e467d6e5c37438178db607c9404d2104dad45e61de7d8562b8b9cefc45
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb x11-utils ffmpeg libgl1-mesa-dri libglx-mesa0 \
    python3-pytest python3-yaml python3-pil python3-venv ca-certificates \
    && rm -rf /var/lib/apt/lists/*
# The Python worker client supports Artefacts' internal batch authentication.
# The 1.0.0 standalone CLI can upload jobs but fails when registering inside a worker.
RUN python3 -m venv --system-site-packages /opt/artefacts-venv \
    && /opt/artefacts-venv/bin/pip install --no-cache-dir artefacts-cli==0.17.4
ENV DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 QT_X11_NO_MITSHM=1
WORKDIR /opt/nodeai-openrmf
COPY . .
CMD ["bash", "-lc", "source /opt/ros/jazzy/setup.bash && source /rmf_demos_ws/install/setup.bash && exec /opt/artefacts-venv/bin/artefacts run \"$ARTEFACTS_JOB_NAME\""]
