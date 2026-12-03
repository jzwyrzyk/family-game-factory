FROM gcr.io/google.com/cloudsdktool/google-cloud-cli@sha256:6113d783c3b7e62b124257e6f290e1b4ceefa71e39e9fa44b3d2eef2573ed52b
WORKDIR /opt/jems
COPY controller/ /opt/jems/
ENV PATH=/usr/lib/google-cloud-sdk/platform/bundledpythonunix/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV CLOUDSDK_CONFIG=/tmp/jems-build-gcloud CLOUDSDK_CORE_DISABLE_PROMPTS=1 CLOUDSDK_CORE_DISABLE_USAGE_REPORTING=true CLOUDSDK_COMPONENT_MANAGER_DISABLE_UPDATE_CHECK=true GIT_TERMINAL_PROMPT=0 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 PYTHONDONTWRITEBYTECODE=1
USER 65532:65532
RUN openssl version && git --version && gcloud version && python3 scripts/ops/dev_fixed_build.py --help
ENTRYPOINT ["python3", "-B", "/opt/jems/scripts/ops/dev_fixed_build.py", "execute"]
