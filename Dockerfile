# Pinned HDR-capable VMAF revision; the models and executable must match.
FROM ubuntu:24.04 AS vmaf-builder
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates curl meson ninja-build gcc g++ nasm pkg-config libzimg-dev \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL --retry 3 https://codeload.github.com/Netflix/vmaf/tar.gz/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82 -o /tmp/vmaf.tar.gz \
    && echo 'a6920f318f54540bcfc5984df2fe401fd8067a196d9b8137907a4bc93bdd2b4d  /tmp/vmaf.tar.gz' | sha256sum -c - \
    && mkdir /src && tar -xzf /tmp/vmaf.tar.gz -C /src --strip-components=1 \
    && meson setup /src/libvmaf/build /src/libvmaf --buildtype=release -Ddefault_library=static -Denable_tests=false -Denable_docs=false -Denable_zimg=true \
    && ninja -C /src/libvmaf/build -j 2 \
    && mkdir -p /vmaf/models && cp /src/libvmaf/build/tools/vmaf /vmaf/vmaf \
    && cp -r /src/model/vmaf_v1.0.16* /src/model/hdr_vmaf_v1.1.8* /vmaf/models/ \
    && cp /src/LICENSE /vmaf/LICENSE

FROM ubuntu:24.04 AS runtime
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    FFMPEG=/usr/lib/jellyfin-ffmpeg/ffmpeg FFPROBE=/usr/lib/jellyfin-ffmpeg/ffprobe \
    INPUT_DIR=/input OUTPUT_DIR=/output DATA_DIR=/config \
    NVIDIA_DRIVER_CAPABILITIES=compute,video,utility
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates curl gnupg pciutils \
    && curl -fsSL https://repo.jellyfin.org/jellyfin_team.gpg.key | gpg --dearmor -o /usr/share/keyrings/jellyfin.gpg \
    && echo 'deb [signed-by=/usr/share/keyrings/jellyfin.gpg] https://repo.jellyfin.org/ubuntu noble main' > /etc/apt/sources.list.d/jellyfin.list \
    && apt-get update && apt-get install -y --no-install-recommends jellyfin-ffmpeg7 libbluray2 libzimg2 intel-opencl-icd ocl-icd-libopencl1 libvulkan1 mesa-vulkan-drivers libegl1 libgl1 \
    && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends mkvtoolnix tesseract-ocr tesseract-ocr-spa && rm -rf /var/lib/apt/lists/*
RUN set -eux; \
    arch=$(dpkg --print-architecture); \
    case "$arch" in \
      amd64) host=x86_64; dovi_sha=1844258e13c26607b32224bf1fa82b595d3b35949f5467405fda560daad32b3f; hdr_sha=06385f37a639d61ba21d4be3150c863846933bc3b58110e094d8fc8f1c2249f2 ;; \
      arm64) host=aarch64; dovi_sha=b4f22a7db56954efe4ed8d02276d0f991799e84602f3584711be6c9df950cb15; hdr_sha=5fb90607cd94296640f1fc2355207b8107b67baac96d37481423d08a9fce437d ;; \
      *) exit 1 ;; \
    esac; \
    curl -fsSL --retry 3 "https://github.com/quietvoid/dovi_tool/releases/download/2.3.4/dovi_tool-2.3.4-$host-unknown-linux-musl.tar.gz" -o /tmp/dovi.tar.gz; \
    echo "$dovi_sha  /tmp/dovi.tar.gz" | sha256sum -c -; \
    curl -fsSL --retry 3 "https://github.com/quietvoid/hdr10plus_tool/releases/download/1.7.2/hdr10plus_tool-1.7.2-$host-unknown-linux-musl.tar.gz" -o /tmp/hdr.tar.gz; \
    echo "$hdr_sha  /tmp/hdr.tar.gz" | sha256sum -c -; \
    mkdir /tmp/dovi-bin /tmp/hdr-bin; tar -xzf /tmp/dovi.tar.gz -C /tmp/dovi-bin; install -m 755 "$(find /tmp/dovi-bin -type f -name dovi_tool -print -quit)" /usr/local/bin/dovi_tool; \
    tar -xzf /tmp/hdr.tar.gz -C /tmp/hdr-bin; install -m 755 "$(find /tmp/hdr-bin -type f -name hdr10plus_tool -print -quit)" /usr/local/bin/hdr10plus_tool; \
    rm -rf /tmp/dovi.tar.gz /tmp/hdr.tar.gz /tmp/dovi-bin /tmp/hdr-bin
WORKDIR /app
COPY requirements.txt ./
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --create-home encoder && mkdir /config /input /output \
    && chown encoder:encoder /config /input /output
COPY --from=vmaf-builder /vmaf /opt/vmaf
COPY hwencoderx ./hwencoderx
ENV CUDA_DEVICE_ORDER=PCI_BUS_ID
USER 10001:10001
EXPOSE 8098
HEALTHCHECK --interval=30s --start-period=90s --timeout=5s CMD /opt/venv/bin/python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8098/api/health',timeout=3)"
CMD ["/opt/venv/bin/python", "-m", "uvicorn", "hwencoderx.app:app", "--host", "0.0.0.0", "--port", "8098", "--workers", "1", "--timeout-graceful-shutdown", "5"]

# Only the official distribution includes the public HWEncoderX application key.
# Never use a personal credential. Image users can read this file.
FROM runtime AS distribution
USER root
RUN --mount=type=secret,id=tmdb_project_api_key,required=true \
    grep -Eq '^[[:xdigit:]]{32}$' /run/secrets/tmdb_project_api_key \
    && install -o 10001 -g 10001 -m 0400 /run/secrets/tmdb_project_api_key /app/hwencoderx/.tmdb-project-api-key
USER 10001:10001
LABEL org.opencontainers.image.source="https://github.com/MacRimi/HWEncoderX" \
      org.opencontainers.image.title="HWEncoderX" \
      org.opencontainers.image.version="4.0" \
      org.opencontainers.image.licenses="MIT"

# The default source build uses the administrator's runtime configuration.
FROM runtime AS local
