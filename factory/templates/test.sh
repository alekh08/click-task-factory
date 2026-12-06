#!/bin/bash
# Verifier entry point. Always (re)writes /logs/verifier/reward.txt.
set -uo pipefail
mkdir -p /logs/verifier
rm -f /logs/verifier/reward.txt
cd /app
/usr/local/bin/python /tests/grader.py 2>&1 | tee /logs/verifier/grader.log
if [ ! -s /logs/verifier/reward.txt ]; then
  echo "grader produced no reward; scoring 0" | tee -a /logs/verifier/grader.log
  echo 0 > /logs/verifier/reward.txt
fi
