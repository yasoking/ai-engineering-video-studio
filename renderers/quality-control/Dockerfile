
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System dependencies
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        ca-certificates \
        fontconfig \
        fonts-noto-core \
        fonts-noto-extra \
    && rm -rf /var/lib/apt/lists/*

# Python API dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Quality control modules
COPY quality_policy.py .
COPY media_analyzer.py .
COPY media_verifier.py .
COPY timing_validator.py .
COPY text_alignment.py .
COPY phrase_grouper.py .
COPY subtitle_verifier.py .
COPY integrity_verifier.py .
COPY quality_processor.py .
COPY audio_normalizer.py .
COPY final_exporter.py .

# REST API
COPY main.py .

# Validate Python syntax during image build
RUN python -m py_compile /app/*.py

# Validate system dependencies
RUN ffmpeg -version \
    && ffprobe -version \
    && fc-match "Noto Sans Arabic" \
    && fc-match "Noto Sans"

EXPOSE 8007

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8007/health', timeout=3)"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8007", "--workers", "1"]
