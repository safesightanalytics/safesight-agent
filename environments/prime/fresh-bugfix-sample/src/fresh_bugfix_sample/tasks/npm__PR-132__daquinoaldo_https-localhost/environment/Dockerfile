FROM node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends git patch python3 ca-certificates && rm -rf /var/lib/apt/lists/*
RUN corepack enable || true
RUN git clone --quiet https://github.com/daquinoaldo/https-localhost.git /repo
WORKDIR /repo
RUN git checkout --quiet --detach ebd0043825ff7b15af66e648f164e71b1825678f \
 && for r in $(git remote); do git remote remove "$r"; done \
 && for b in $(git for-each-ref --format='%(refname)' refs/heads refs/tags); do git update-ref -d "$b"; done \
 && git reflog expire --expire=now --all \
 && git gc --prune=now --quiet
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 CI=true
RUN pnpm install --no-frozen-lockfile || true

# Pre-generate localhost certificates while the build still has network.
# The verifier runs with no network, and this package otherwise downloads mkcert.
RUN node --experimental-strip-types -e 'import { getCerts } from "./src/certs.ts"; await getCerts()'

# Harbor runs no-network tasks behind an egress sidecar that has an IPv4 address
# but no IPv6 address. With Node's default verbatim DNS order this server binds
# "localhost" to ::1, while clients that resolve "localhost" with AI_ADDRCONFIG
# get only 127.0.0.1 and fail with ECONNREFUSED. Prefer IPv4 so both agree.
ENV NODE_OPTIONS=--dns-result-order=ipv4first
