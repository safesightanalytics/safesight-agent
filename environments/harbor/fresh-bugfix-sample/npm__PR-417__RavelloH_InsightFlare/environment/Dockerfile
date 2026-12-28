FROM node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends git patch python3 ca-certificates && rm -rf /var/lib/apt/lists/*
RUN corepack enable || true
RUN git clone --quiet https://github.com/RavelloH/InsightFlare.git /repo
RUN git checkout --quiet --detach dbc01f0bee3865d2b1c07349a98c4b042187b64f \
 && for r in $(git remote); do git remote remove "$r"; done \
 && for b in $(git for-each-ref --format='%(refname)' refs/heads refs/tags); do git update-ref -d "$b"; done \
 && git reflog expire --expire=now --all \
 && git gc --prune=now --quiet
WORKDIR /repo
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 CI=true
RUN pnpm install --no-frozen-lockfile || true
