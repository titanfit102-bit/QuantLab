#!/usr/bin/env bash
set -euo pipefail

message=$1
git add -A -- research/autonomy research/ledger.json evidence
if git diff --cached --quiet; then
  exit 0
fi
git -c user.name='github-actions[bot]' \
    -c user.email='41898282+github-actions[bot]@users.noreply.github.com' commit -m "$message"
authorization=$(printf 'x-access-token:%s' "$QUANTLAB_PUBLISH_TOKEN" | base64 -w0)
printf '::add-mask::%s\n' "$authorization"
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.https://github.com/.extraheader \
  GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $authorization" \
  git push origin HEAD:refs/heads/main
