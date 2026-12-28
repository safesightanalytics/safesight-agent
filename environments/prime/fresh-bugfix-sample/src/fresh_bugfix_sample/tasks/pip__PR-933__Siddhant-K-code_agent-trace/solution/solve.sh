#!/bin/bash
# Reference solution: apply the upstream fix (gold patch) to /repo.
set -euo pipefail
cd /repo
git apply --whitespace=nowarn /solution/gold.patch || patch --batch --forward -p1 -i /solution/gold.patch
