# Only for local builds via container/readers.json. The lean download is separate.
FROM packages AS resources
COPY setup_ocr.py setup_tika.py ./
COPY aidocprep/parsers/runtime.py ./aidocprep/parsers/
COPY container/tika/ /tika/
# Use pre-verified downloads when available. Never copy the upstream JAR to a runtime layer.
RUN --mount=type=bind,target=/checkout --mount=type=cache,target=/cache \
    if [ -d /checkout/.runtime ]; then cp -R /checkout/.runtime .; fi \
    && python setup_ocr.py && python setup_tika.py \
    && python /tika/build.py build .runtime/tika-app-3.4.0.jar /office.jar --cache /cache

FROM packages AS common
RUN --network=none --mount=from=vision,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-index --no-deps /wheels/*.whl
RUN --network=none --mount=from=barcode,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-index --no-deps /wheels/*.whl
# Downloads use root-only temporary files. Install them readably for the runtime UID.
RUN --network=none --mount=from=resources,source=/opt/aidocprep/.runtime,target=/inputs \
    install -d .runtime/photo-ocr .runtime/tessdata \
    && install -m 644 /inputs/photo-ocr/* .runtime/photo-ocr/ \
    && install -m 644 /inputs/tessdata/* .runtime/tessdata/
COPY --from=resources /office.jar .runtime/tika-app-3.4.0.jar
COPY licenses/models/NOTICE.md /licenses/models/NOTICE.md
COPY licenses/native/NOTICE.txt /licenses/native/NOTICE.txt
COPY --from=vision /opencv/opencv/LICENSE /licenses/native/OpenCV-LICENSE
COPY setup_ocr.py setup_tika.py ./
COPY aidocprep/ ./aidocprep/
COPY web/ ./web/
COPY LICENSE THIRD_PARTY_NOTICES.md app.py converter.py ./
USER 10001:10001
RUN --network=none python setup_ocr.py && python -m pip check && test -r .runtime/tika-app-3.4.0.jar
USER root
EXPOSE 8765
CMD ["python", "app.py", "--container"]

FROM common AS readers
ENV AIDOCPREP_EDITION=readers
RUN --network=none --mount=type=bind,source=container,target=/review \
    --mount=from=recipe,target=/recipe python /recipe/inventory.py
USER 10001:10001

# Only the explicit opt-in target can access the private decoder stage.
FROM common AS readers-heic
ENV AIDOCPREP_EDITION=readers-heic
COPY --from=decoder /out/ /
RUN --network=none --mount=type=bind,source=container,target=/review \
    ldconfig && python /usr/share/doc/aidocprep-heif/verify.py \
    && python -m pip check && python /review/full.py
USER 10001:10001
