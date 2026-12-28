FROM golang:1.27-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git patch python3 ca-certificates && rm -rf /var/lib/apt/lists/*
ENV GOTOOLCHAIN=auto
RUN git clone --quiet https://github.com/kenn-io/kata.git /repo
RUN git checkout --quiet --detach ba04e3e97300f4fb8cda846ad79c1289a2ffa6dd \
 && for r in $(git remote); do git remote remove "$r"; done \
 && for b in $(git for-each-ref --format='%(refname)' refs/heads refs/tags); do git update-ref -d "$b"; done \
 && git reflog expire --expire=now --all \
 && git gc --prune=now --quiet
WORKDIR /repo
RUN go mod download all || go mod download || true
RUN go test -count=0 ./... >/dev/null 2>&1 || true
