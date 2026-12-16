# syntax=docker/dockerfile:1
# Context: exact official v0.14.0 checkout after apply_media.py.
# Named context media_overlay: this directory. Pin NODE_IMAGE to a digest.
ARG NODE_IMAGE
FROM ${NODE_IMAGE} AS frontend
ARG BUILD_HASH=f8e9e6cef585b4bb83029d717ac4bef47ddb2a28
WORKDIR /app
COPY . .
COPY --from=media_overlay manifest.json verify_frontend.mjs verify_message_file_limit.mjs /media-overlay/
RUN node /media-overlay/verify_frontend.mjs /app \
    && node /media-overlay/verify_message_file_limit.mjs /app
# Retain native v0.14.0 scripts; Node CUDA is unused by the exported browser build.
RUN ONNXRUNTIME_NODE_INSTALL_CUDA=skip npm ci --force
ENV APP_BUILD_HASH=${BUILD_HASH}
ENV APP_BUILD_CHANNEL=stable
# Native Vite reads the package version from the npm lifecycle environment.
ENV npm_package_version=0.14.0
ARG NODE_OPTIONS=""
ENV NODE_OPTIONS=${NODE_OPTIONS}
# Keep the native prebuild/fetch/Vite pipeline; its npm build script hard-codes
# a 12288 MiB heap. Use the existing 5120 MiB heap within the 6912 MiB build cap.
RUN node --version && npm --version \
    && npm run prebuild \
    && npm run pyodide:fetch \
    && node --max-old-space-size=5120 node_modules/vite/bin/vite.js build

FROM scratch AS export
COPY --from=frontend /app/build /build
