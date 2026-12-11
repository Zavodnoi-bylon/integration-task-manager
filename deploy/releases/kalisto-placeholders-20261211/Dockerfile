ARG BASE_IMAGE=kalisto-placeholder-base:20261211
FROM ${BASE_IMAGE} AS patched
COPY --chown=10001:10001 destination_contract.py destination_service.py /opt/integration-task-manager/app/services/
COPY --chown=10001:10001 system_prompt.md /opt/integration-task-manager/content/destination/system_prompt.md
FROM patched AS test
COPY tests /tmp/placeholder-tests
ENV PYTHONPATH=/opt/integration-task-manager
WORKDIR /tmp/placeholder-tests
RUN python -m unittest discover -p 'test_*.py' -v
FROM patched AS production
