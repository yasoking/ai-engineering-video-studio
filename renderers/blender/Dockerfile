FROM python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV DEBIAN_FRONTEND=noninteractive

ENV BLENDER_VERSION=4.5.0
ENV LIBGL_ALWAYS_SOFTWARE=1
ENV GALLIUM_DRIVER=llvmpipe
ENV LP_NUM_THREADS=4
ENV OMP_NUM_THREADS=4

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    xz-utils \
    ffmpeg \
    xvfb \
    xauth \
    libgl1 \
    libgl1-mesa-dri \
    libegl1 \
    libglx-mesa0 \
    libx11-6 \
    libxi6 \
    libxrender1 \
    libxfixes3 \
    libxkbcommon0 \
    libxxf86vm1 \
    libsm6 \
    libice6 \
    libgomp1 \
    libdbus-1-3 \
    fonts-noto-core \
    fonts-noto-extra \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/blender \
    && curl -fSL --retry 3 \
    "https://download.blender.org/release/Blender4.5/blender-${BLENDER_VERSION}-linux-x64.tar.xz" \
    -o /tmp/blender.tar.xz \
    && tar -xJf /tmp/blender.tar.xz \
    -C /opt/blender --strip-components=1 \
    && rm /tmp/blender.tar.xz \
    && ln -s /opt/blender/blender /usr/local/bin/blender

COPY requirements.txt .

RUN pip install -r requirements.txt

COPY . .

EXPOSE 8003

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8003"]