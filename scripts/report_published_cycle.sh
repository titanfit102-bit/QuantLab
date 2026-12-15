#!/usr/bin/env bash
set -euo pipefail

revision=$(cat "$QUANTLAB_PUBLISHED_REVISION")
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
snapshot=$(mktemp -d "$RUNNER_TEMP/quantlab-snapshot.XXXXXX")
git archive "$revision" | tar -xf - -C "$snapshot"
cd "$snapshot"
python3 -m scripts.monitor_research --revision "$revision" \
  --cycle-status "$1" --output "$RUNNER_TEMP/quantlab-cycle-report"
