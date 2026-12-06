# Verifier environment (separate from the agent sandbox): a clean checkout of
# {repo_name} at {base_commit}. Harbor overlays the agent's /app/src here before
# running /tests/test.sh, so the agent can never modify the tests or the grader.
FROM {base_image}

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates less \
 && rm -rf /var/lib/apt/lists/*

RUN git init --quiet /app \
 && git -C /app remote add origin {repo_url} \
 && git -C /app fetch --quiet --depth 1 origin {base_commit} \
 && git -C /app checkout --quiet --detach FETCH_HEAD \
 && test "$(git -C /app rev-parse HEAD)" = "{base_commit}"

WORKDIR /app
RUN pip install -e . && pip install pytest=={pytest_version}

COPY . /tests
RUN chmod +x /tests/test.sh
