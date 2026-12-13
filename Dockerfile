# Linux/amd64. The default target is lean. The optional full build is local only.
FROM python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e AS full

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
RUN --mount=type=cache,target=/tmp/.cache/pip \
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

# BuildKit skips the full target, including the entire .runtime tree.
FROM python:3.14-alpine@sha256:79f85c2af9a373515e2984df6b14215f22bb6b1015de7b3f007d9563a8cf5b75 AS assemble
WORKDIR /inputs
ADD --checksum=sha256:8a7329b25131f64b2bea284155f0824876b1af9f4a2f970e6335751d97dfa6dd https://raw.githubusercontent.com/python/cpython/v3.14.11/Doc/license.rst ./python.rst
ADD --checksum=sha256:31b15de82aa19a845156169a17a5488bf597e561b2c318d159ed583139b25e87 https://raw.githubusercontent.com/python/cpython/v3.14.11/Modules/expat/COPYING ./expat
ADD --checksum=sha256:f8af382de7e29a73c726f9c70770498ddd99e2c4702489ed6e634f0b68597c95 https://raw.githubusercontent.com/python/cpython/v3.14.11/Modules/_hacl/Hacl_Hash_SHA2.c ./hacl.c
ADD --checksum=sha256:b870108ec5e7790e9f9919064f1b9421d62d5f9b0e6c230c6adf7ea2da62e97b https://raw.githubusercontent.com/ifduyue/musl/v1.2.6/COPYRIGHT ./musl
ADD --checksum=sha256:e32ff4e00d9d94930537635291da39e7e612703334bf6fde8c7f1686fe8a45a2 https://raw.githubusercontent.com/madler/zlib/v1.4/LICENSE ./zlib
ADD --checksum=sha256:a352e7e428770286cc899e2542b6cdaedb2b4953ff269a210103ec58f6198a61 https://files.pythonhosted.org/packages/07/6c/aa3f2f849e01cb6a001cd8554a88d4c77c5c1a31c95bdf1cf9301e6d9ef4/defusedxml-0.7.1-py2.py3-none-any.whl ./defusedxml.whl
COPY container/lean.py container/lean.json ./
RUN --network=none python -B lean.py assemble
WORKDIR /rootfs/opt/aidocprep
COPY aidocprep/*.py ./aidocprep/
COPY parsers/*.py ./parsers/
COPY web/ ./web/
COPY LICENSE THIRD_PARTY_NOTICES.md app.py converter.py ./

FROM scratch AS lean
COPY --from=assemble /rootfs/ /
ENV PATH=/usr/local/bin PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 HOME=/tmp
WORKDIR /opt/aidocprep
USER 10001:10001
EXPOSE 8765
CMD ["python", "app.py", "--container"]
