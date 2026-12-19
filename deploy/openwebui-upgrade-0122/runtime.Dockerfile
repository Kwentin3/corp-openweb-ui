ARG OPENWEBUI_BASE_IMAGE=ghcr.io/open-webui/open-webui:v0.12.2@sha256:10e6a78ba2d172493460a9e8a92c496aaa7a64dc4d26d622a2e95e0c736081c9
ARG WEB_FILE_HANDOFF_BASE=web-pdf-probe
FROM ${OPENWEBUI_BASE_IMAGE} AS web-pdf-probe
COPY web-pdf-probe/ /usr/local/lib/openwebui-web-pdf-probe/
RUN cd /usr/local/lib/openwebui-web-pdf-probe \
    && sha256sum -c patch.sha256 \
    && cd /app \
    && sha256sum -c /usr/local/lib/openwebui-web-pdf-probe/source.sha256 \
    && git -c core.autocrlf=false apply --check /usr/local/lib/openwebui-web-pdf-probe/upstream-32523.patch \
    && git -c core.autocrlf=false apply /usr/local/lib/openwebui-web-pdf-probe/upstream-32523.patch \
    && sha256sum -c /usr/local/lib/openwebui-web-pdf-probe/candidate.sha256 \
    && python /usr/local/lib/openwebui-web-pdf-probe/verify_probe.py /app
LABEL corp.web_pdf_probe.upstream="a5942da0a264b4e97a5d6a18adea7d4fcbfc275a"

FROM ${WEB_FILE_HANDOFF_BASE} AS web-file-handoff
COPY web-file-handoff/ /usr/local/lib/openwebui-web-file-handoff/
RUN cd /usr/local/lib/openwebui-web-file-handoff \
    && sha256sum -c patch.sha256 \
    && cd /app \
    && sha256sum -c /usr/local/lib/openwebui-web-file-handoff/source.sha256 \
    && git -c core.autocrlf=false apply --check /usr/local/lib/openwebui-web-file-handoff/files-user.patch \
    && git -c core.autocrlf=false apply /usr/local/lib/openwebui-web-file-handoff/files-user.patch \
    && sha256sum -c /usr/local/lib/openwebui-web-file-handoff/candidate.sha256 \
    && python /usr/local/lib/openwebui-web-file-handoff/verify_handoff.py /app
LABEL corp.web_file_handoff="native-files-user-v0.12.2"
COPY web-link-metadata/ /usr/local/lib/openwebui-web-link-metadata/
RUN cd /usr/local/lib/openwebui-web-link-metadata \
    && sha256sum -c patch.sha256 \
    && cd /app \
    && sha256sum -c /usr/local/lib/openwebui-web-link-metadata/source.sha256 \
    && git -c core.autocrlf=false apply --check /usr/local/lib/openwebui-web-link-metadata/metadata.patch \
    && git -c core.autocrlf=false apply /usr/local/lib/openwebui-web-link-metadata/metadata.patch \
    && sha256sum -c /usr/local/lib/openwebui-web-link-metadata/candidate.sha256
LABEL corp.web_link_metadata="native-documents-v0.12.2"
COPY brotli-compat/ /usr/local/lib/openwebui-brotli-compat/
RUN cd /usr/local/lib/openwebui-brotli-compat \
    && sha256sum -c wheel.sha256 \
    && python -m pip install --no-index --find-links . --no-deps --no-cache-dir --require-hashes -r requirements.txt \
    && python -m pip check \
    && python verify_codec.py
LABEL corp.brotlicffi.version="1.2.1.0"

FROM web-file-handoff AS backend
ARG BUILD_HASH
ENV WEBUI_BUILD_HASH=${BUILD_HASH}
ENV WEBUI_BUILD_CHANNEL=unknown
RUN python -c "import os,re; assert re.fullmatch('[0-9a-f]{64}', os.environ['WEBUI_BUILD_HASH'])"
COPY tool-context/ /usr/local/lib/openwebui-tool-context/
COPY media-upload/ /usr/local/lib/openwebui-media-upload/
RUN python /usr/local/lib/openwebui-tool-context/apply_context.py --check \
    && python /usr/local/lib/openwebui-tool-context/apply_context.py \
    && python /usr/local/lib/openwebui-tool-context/verify_context.py -v \
    && python /usr/local/lib/openwebui-media-upload/apply_media.py /app --backend-only --check \
    && python /usr/local/lib/openwebui-media-upload/apply_media.py /app --backend-only \
    && python /usr/local/lib/openwebui-media-upload/verify_backend.py /app
COPY provider-context/ /usr/local/lib/openwebui-provider-capture/
COPY provider-context/provider_context_capture.py /app/backend/open_webui/utils/provider_context_capture.py
COPY provider-context/capture_control.py /app/backend/open_webui/utils/provider_capture_control.py
RUN python /usr/local/lib/openwebui-provider-capture/apply_capture.py --check \
    && python /usr/local/lib/openwebui-provider-capture/apply_capture.py \
    && python -m unittest discover -s /usr/local/lib/openwebui-provider-capture -p verify_capture.py -v
COPY provider-response/ /usr/local/lib/openwebui-provider-response/
RUN python /usr/local/lib/openwebui-provider-response/verify_installer.py \
    && python /usr/local/lib/openwebui-provider-response/apply_response.py --check \
    && python /usr/local/lib/openwebui-provider-response/apply_response.py \
    && python /usr/local/lib/openwebui-provider-response/apply_response.py --check
FROM backend AS runtime
ARG BUILD_HASH
RUN python -c "import pathlib,shutil; p=pathlib.Path('/app/build'); assert p.is_dir(); shutil.rmtree(p)"
COPY build/ /app/build/
COPY frontend-receipt.json /usr/local/lib/openwebui-media-upload/frontend-receipt.json
COPY frontend-files.json /usr/local/lib/openwebui-media-upload/frontend-files.json
COPY status-position-manifest.json /usr/local/lib/openwebui-media-upload/status-position-manifest.json
COPY verify_frontend_artifact.py /usr/local/lib/openwebui-media-upload/verify_frontend_artifact.py
RUN python /usr/local/lib/openwebui-media-upload/verify_frontend_artifact.py
LABEL corp.upstream.version="0.12.2" \
      corp.upstream.commit="6a18585ff4c2e5f6805f682222cfbc46dc669ef8" \
      corp.overlay="native-media-responses-context-and-provider-capture" \
      corp.provider_context_capture="available-default-off" \
      corp.provider_response_barrier="available-default-off" \
      corp.frontend.build="${BUILD_HASH}"
