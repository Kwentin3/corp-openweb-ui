# Use the exact accepted native-budget gateway as the parent, preserving its
# existing positive-floor patch and all provider/budget dependencies.
ARG LITELLM_BASE_IMAGE
FROM ${LITELLM_BASE_IMAGE}

COPY requirements-morphology.txt /tmp/anonymizer-morphology.txt
# The accepted runtime omits pip but retains Python's native ensurepip.
# No installer or package download runs at container startup.
RUN python -m ensurepip \
 && python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r /tmp/anonymizer-morphology.txt \
 && python -m pip check \
 && python -m pip uninstall -y pip
