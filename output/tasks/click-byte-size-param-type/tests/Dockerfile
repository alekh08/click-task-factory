# Verifier environment (separate from the agent sandbox): a clean checkout of
# pallets/click at cf19179e8e2fd54c601378cec9e0d21bb12b6fb1. Harbor overlays the agent's /app/src here before
# running /tests/test.sh, so the agent can never modify the tests or the grader.
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates less \
 && rm -rf /var/lib/apt/lists/*

RUN git init --quiet /app \
 && git -C /app remote add origin https://github.com/pallets/click.git \
 && git -C /app fetch --quiet --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && git -C /app checkout --quiet --detach FETCH_HEAD \
 && test "$(git -C /app rev-parse HEAD)" = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

WORKDIR /app
RUN pip install -e . && pip install pytest==9.0.2

COPY . /tests
RUN chmod +x /tests/test.sh
