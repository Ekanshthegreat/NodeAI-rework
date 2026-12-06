# Official Open-RMF Jazzy demo image; the digest pins the simulator and office assets.
FROM ghcr.io/open-rmf/rmf/rmf_demos@sha256:2691e3e467d6e5c37438178db607c9404d2104dad45e61de7d8562b8b9cefc45
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb x11-utils ffmpeg libgl1-mesa-dri libglx-mesa0 \
    python3-pytest python3-yaml curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fL https://github.com/art-e-fact/artefacts-bins/releases/download/1.0.0/artefacts_linux-x64 -o /usr/local/bin/artefacts \
    && curl -fL https://github.com/art-e-fact/artefacts-bins/releases/download/1.0.0/artefacts_linux-x64.sha256 -o /tmp/artefacts.sha256 \
    && cd /usr/local/bin && printf '%s  artefacts\n' "$(cut -d ' ' -f 1 /tmp/artefacts.sha256)" | sha256sum -c - \
    && chmod +x /usr/local/bin/artefacts
ENV DISPLAY=:99 LIBGL_ALWAYS_SOFTWARE=1 QT_X11_NO_MITSHM=1
WORKDIR /opt/nodeai-openrmf
COPY . .
CMD ["bash", "-lc", "source /opt/ros/jazzy/setup.bash && source /rmf_demos_ws/install/setup.bash && exec artefacts run \"$ARTEFACTS_JOB_NAME\""]
