#!/bin/bash
# Harbor verifier entrypoint. Grades the agent's changes in /repo with the task's
# test patch and writes the reward to /logs/verifier/reward.txt (1 = resolved, 0 = not).
# TESTS_DIR and VERIFIER_DIR can be overridden to run the verifier outside a container.
TESTS_DIR="${TESTS_DIR:-/tests}"
export VERIFIER_DIR="${VERIFIER_DIR:-/logs/verifier}"
mkdir -p "$VERIFIER_DIR"
python3 "$TESTS_DIR/grade.py"
