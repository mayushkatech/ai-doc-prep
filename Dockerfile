# Full local workspace for Linux/amd64. Prepare the verified models and JAR
# with setup_ocr.py and setup_tika.py before building.
FROM python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    AIDOCPREP_RUNTIME=/opt/aidocprep/.runtime HOME=/tmp
WORKDIR /opt/aidocprep

RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-noto-core=20201225-2 \
    libgl1=1.7.0-1+b2 \
    libglib2.0-0t64=2.84.4-3~deb13u5 \
    libgomp1=14.2.0-19 \
    libwpd-tools=0.10.3-2+b2 \
    openjdk-21-jdk-headless=21.0.13.1+2-1~deb13u1 \
    tesseract-ocr=5.5.0-1+b1 \
    tesseract-ocr-eng=1:4.1.0-2 \
    && rm -rf /var/lib/apt/lists/*

COPY container/requirements.lock ./container/
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --disable-pip-version-check --only-binary=:all: --require-hashes \
    -r container/requirements.lock && python -m pip check

COPY .runtime/ ./.runtime/
COPY setup_ocr.py setup_tika.py ./
COPY parsers/ ./parsers/
RUN --network=none python setup_ocr.py && python setup_tika.py

COPY aidocprep/ ./aidocprep/
COPY web/ ./web/
COPY LICENSE THIRD_PARTY_NOTICES.md app.py converter.py ./
USER 10001:10001
EXPOSE 8765
CMD ["python", "app.py", "--container"]
