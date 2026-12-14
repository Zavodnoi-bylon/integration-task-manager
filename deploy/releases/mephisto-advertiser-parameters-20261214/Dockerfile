ARG BASE_IMAGE=mephisto-tails-base:20261214
FROM ${BASE_IMAGE} AS baseline-test
COPY --chown=10001:10001 tests/ /app/tests/
ENV PYTHONPATH=/app:/opt/integration-task-manager
RUN python /app/tests/check_release.py baseline
FROM ${BASE_IMAGE} AS patched
COPY --chown=10001:10001 api.py canonical.py dto.py gateway.py /usr/local/lib/python3.12/site-packages/dest_miniapp/
COPY --chown=10001:10001 web/ /usr/local/lib/python3.12/site-packages/dest_miniapp/web/
FROM patched AS test
COPY --chown=10001:10001 tests/ /app/tests/
COPY --from=baseline-test /tmp/baseline-failures.json /tmp/baseline-failures.json
ENV PYTHONPATH=/app:/opt/integration-task-manager
RUN python /app/tests/check_release.py candidate
FROM patched AS production
