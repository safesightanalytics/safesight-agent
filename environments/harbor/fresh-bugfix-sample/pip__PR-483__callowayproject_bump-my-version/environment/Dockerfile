FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git patch ca-certificates && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv
RUN git clone --quiet https://github.com/callowayproject/bump-my-version.git /repo
RUN git checkout --quiet --detach 5970bc177cc30e7b1f287ffc035ec8523cf5c814 \
 && for r in $(git remote); do git remote remove "$r"; done \
 && for b in $(git for-each-ref --format='%(refname)' refs/heads refs/tags); do git update-ref -d "$b"; done \
 && git reflog expire --expire=now --all \
 && git gc --prune=now --quiet
WORKDIR /repo
RUN uv venv --python 3.13 /opt/venv \
 && uv pip install --python /opt/venv/bin/python pytest pytest-asyncio pytest-mock \
 && for spec in '.[test]' '.[tests]' '.[dev]' '.'; do uv pip install --python /opt/venv/bin/python -e "$spec" && break; done || true
ENV PATH=/opt/venv/bin:$PATH
