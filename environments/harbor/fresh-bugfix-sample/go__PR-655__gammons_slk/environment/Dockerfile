FROM golang:1.27-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git patch python3 ca-certificates && rm -rf /var/lib/apt/lists/*
ENV GOTOOLCHAIN=auto
RUN git clone --quiet https://github.com/gammons/slk.git /repo
RUN git checkout --quiet --detach 70fef2c1b86f3fefe67ba29fa93f3f1109f6d6bb \
 && for r in $(git remote); do git remote remove "$r"; done \
 && for b in $(git for-each-ref --format='%(refname)' refs/heads refs/tags); do git update-ref -d "$b"; done \
 && git reflog expire --expire=now --all \
 && git gc --prune=now --quiet
WORKDIR /repo
RUN go mod download all || go mod download || true
RUN go test -count=0 ./... >/dev/null 2>&1 || true
