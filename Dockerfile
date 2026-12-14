# Linux/amd64. The default target is lean. The optional full build is local only.
FROM python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e AS base

# OCR uses still images. Build only the OpenCV modules it needs.
FROM scratch AS cvsource
ADD --checksum=sha256:9002add14b121b9a0d64dcaff48e5cac69a7987efcf2847f7db075c2d3b9633b https://files.pythonhosted.org/packages/6b/51/33b8c7255f3bdd920d6238aa478faf1e2136d5a51f17d826c13902ca7195/opencv_python_headless-5.1.0.95.tar.gz /

FROM base AS cvtools
COPY container/vision.lock /
RUN python -m pip download --require-hashes --only-binary=:all: -d /wheels -r /vision.lock

FROM base AS vision
RUN apt-get update && apt-get install -y --no-install-recommends \
    cmake g++ make ninja-build libjpeg62-turbo-dev libpng-dev && rm -rf /var/lib/apt/lists/*
COPY container/vision.lock /
RUN --network=none --mount=from=cvtools,source=/wheels,target=/wheels \
    python -m pip install --no-index --find-links=/wheels --require-hashes -r /vision.lock
COPY --from=cvsource /opencv_python_headless-5.1.0.95.tar.gz /sources/
ENV CMAKE_BUILD_PARALLEL_LEVEL=4 ENABLE_HEADLESS=1 \
    CMAKE_ARGS="-DBUILD_LIST=core,imgproc,imgcodecs,python3 -DWITH_FFMPEG=OFF -DWITH_IPP=OFF -DWITH_OPENCL=OFF -DWITH_LAPACK=OFF -DWITH_OPENEXR=OFF -DWITH_AVIF=OFF -DWITH_WEBP=OFF -DWITH_TIFF=OFF -DWITH_OPENJPEG=OFF -DWITH_JASPER=OFF -DWITH_ITT=OFF -DCPU_DISPATCH="
# The reduced build has no Feature2D stubs. Exclude the typing marker and
# unused cascade datasets from packaging, leaving the runtime sources intact.
WORKDIR /opencv
RUN --network=none echo '9002add14b121b9a0d64dcaff48e5cac69a7987efcf2847f7db075c2d3b9633b  /sources/opencv_python_headless-5.1.0.95.tar.gz' | sha256sum -c - \
    && tar -xzf /sources/*.tar.gz --strip-components=1 \
    && sed -i '1i# AIDocPrep omitted unused type stubs and cascade data for the still-image build.' cmake/package/install_package.cmake \
    && sed -i '/py\.typed/d; s/mat_wrapper misc utils typing/mat_wrapper misc utils/; /haarcascades/d' cmake/package/install_package.cmake \
    && python -m pip wheel --no-index --no-deps --no-build-isolation -w /wheels .

FROM base AS toolchain
RUN apt-get update && apt-get install -y --no-install-recommends cmake g++ make pkg-config && rm -rf /var/lib/apt/lists/*
WORKDIR /build

FROM toolchain AS zxing
COPY container/zxing/ ./
RUN --mount=type=cache,target=/zxing-cache,sharing=locked python build.py fetch
RUN --network=none python build.py compile

FROM toolchain AS heif
COPY container/heif/ ./
RUN --mount=type=cache,target=/heif-cache python build.py fetch
RUN --network=none python build.py compile

FROM base AS tika
COPY container/tika/ /tika/
COPY .runtime/tika-app-3.4.0.jar /upstream.jar
RUN --mount=type=cache,target=/cache python /tika/build.py build /upstream.jar /tika-app-3.4.0.jar --cache /cache

FROM base AS system

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 \
    AIDOCPREP_RUNTIME=/opt/aidocprep/.runtime HOME=/tmp
WORKDIR /opt/aidocprep

RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-noto-core=20201225-2 \
    libgomp1=14.2.0-19 \
    libwpd-tools=0.10.3-2+b2 \
    openjdk-21-jdk-headless=21.0.13.1+2-1~deb13u1 \
    pandoc=3.1.11.1+ds-2 \
    pandoc-data=3.1.11.1-3 \
    tesseract-ocr=5.5.0-1+b1 \
    tesseract-ocr-eng=1:4.1.0-2 \
    && rm -rf /var/lib/apt/lists/*

FROM system AS packages
COPY container/requirements.lock ./container/
RUN --mount=type=cache,target=/tmp/.cache/pip \
    python -m pip install --disable-pip-version-check --no-deps --only-binary=:all: --require-hashes \
    -r container/requirements.lock && rm -r /usr/local/lib/python3.14/site-packages/onnxruntime/datasets

FROM packages AS full
ENV AIDOCPREP_EDITION=full
RUN --network=none --mount=from=vision,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-index --no-deps /wheels/*.whl
RUN --network=none --mount=from=zxing,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-index --no-deps /wheels/*.whl
COPY --from=heif /out/ /
RUN --network=none ldconfig && python /usr/share/doc/aidocprep-heif/verify.py && python -m pip check

RUN --network=none --mount=type=bind,source=.runtime,target=/inputs \
    install -d .runtime/photo-ocr .runtime/tessdata \
    && install -m 644 /inputs/photo-ocr/* .runtime/photo-ocr/ \
    && install -m 644 /inputs/tessdata/* .runtime/tessdata/
COPY --from=tika /tika-app-3.4.0.jar ./.runtime/
COPY licenses/models/NOTICE.md /licenses/models/NOTICE.md
COPY licenses/native/NOTICE.txt /licenses/native/NOTICE.txt
COPY --from=vision /opencv/opencv/LICENSE /licenses/native/OpenCV-LICENSE
COPY setup_ocr.py setup_tika.py ./
COPY aidocprep/ ./aidocprep/
RUN --network=none python setup_ocr.py

COPY web/ ./web/
COPY LICENSE THIRD_PARTY_NOTICES.md app.py converter.py ./
RUN --network=none --mount=type=bind,source=container,target=/review python /review/full.py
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
COPY aidocprep/parsers/*.py ./aidocprep/parsers/
COPY web/ ./web/
COPY LICENSE THIRD_PARTY_NOTICES.md app.py converter.py ./

FROM scratch AS lean
COPY --from=assemble /rootfs/ /
ARG AIDOCPREP_REVISION
ENV AIDOCPREP_EDITION=lean AIDOCPREP_REVISION=$AIDOCPREP_REVISION
ENV PATH=/usr/local/bin PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 HOME=/tmp
WORKDIR /opt/aidocprep
USER 10001:10001
EXPOSE 8765
CMD ["python", "app.py", "--container"]
