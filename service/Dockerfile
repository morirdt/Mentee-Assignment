FROM python:3.14-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
# pip is not needed at runtime, and the packages bundled inside it can carry CVEs
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
    && pip uninstall --yes pip

COPY hello_world.py .

# Declared last so a new version does not invalidate the dependency layer
ARG APP_VERSION=0.0.0-dev
ENV APP_VERSION=$APP_VERSION
LABEL org.opencontainers.image.version=$APP_VERSION

# Numeric so orchestrators can verify it is not root
USER 10001:10001
EXPOSE 8080
# Keep idle connections open longer than the load balancer does (60s), or it can reuse a closed one and return a 502
CMD ["uvicorn", "hello_world:app", "--host=0.0.0.0", "--port=8080", "--timeout-keep-alive=65"]
