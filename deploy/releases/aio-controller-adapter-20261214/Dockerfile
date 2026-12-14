# Build runner verifies/tag-pins baseline sha256:41ba14f73c658327a21f9ae896bd26a3d2202d5548987f7c4f4f398b8c7d0187.
ARG BASE_IMAGE=aio-controller-worker-base:20261214
FROM ${BASE_IMAGE} AS candidate
USER root
COPY requirements.controller.lock /tmp/controller-requirements.lock
RUN python -m pip install --no-cache-dir --no-deps --requirement /tmp/controller-requirements.lock && python -m pip check
USER 10001:10001
COPY --chown=10001:10001 controller.py /app/app/integrations/aio/controller.py
COPY --chown=10001:10001 worker.py /app/app/workers/aio_advertisers.py
COPY --chown=10001:10001 advertiser_scheduling.py /app/app/workers/advertiser_scheduling.py

FROM candidate AS test
COPY --chown=10001:10001 tests /tmp/controller-tests
RUN python -m unittest discover -s /tmp/controller-tests -v

FROM candidate AS production
