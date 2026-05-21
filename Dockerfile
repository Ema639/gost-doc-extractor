# ── Base: CUDA 11.8 runtime for EasyOCR GPU support ──────────────────────────
FROM nvidia/cuda:11.8.0-cudnn8-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# System deps:
#   poppler-utils  → pdf2image (pdfinfo / pdftoppm)
#   libgl1         → OpenCV headless still needs libGL at runtime
#   python3.11     → pinned interpreter
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3.11 \
        python3-pip \
        python3.11-dev \
        poppler-utils \
        libgl1-mesa-glx \
        libglib2.0-0 \
        libsm6 \
        libxrender1 \
        libxext6 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/bin/python3.11 /usr/bin/python3 \
    && ln -sf /usr/bin/python3.11 /usr/bin/python

WORKDIR /app

# Install Python dependencies first (layer-cache friendly)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Pre-download EasyOCR models during image build (avoids cold-start delay)
# Models are cached to /root/.EasyOCR/
RUN python -c "\
import easyocr; \
print('Downloading EasyOCR models …'); \
easyocr.Reader(['ru', 'en'], gpu=False); \
print('Models ready.')"

# Copy application source
COPY src/ ./src/

# ── Processor entry point ──────────────────────────────────────────────────
CMD ["python", "-m", "src.main"]
