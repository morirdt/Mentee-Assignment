FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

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
CMD ["uvicorn", "hello_world:app", "--host=0.0.0.0", "--port=8080"]
