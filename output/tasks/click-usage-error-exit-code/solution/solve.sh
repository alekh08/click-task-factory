#!/bin/bash
# Oracle: apply the reference implementation to the base commit.
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch
git status --short
