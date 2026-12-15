#!/usr/bin/env bash
set -euo pipefail

message=$1
target=${2:-refs/heads/main}
git check-ref-format "$target"
git add -A -- research/autonomy research/ledger.json evidence
if git diff --cached --quiet; then
  exit 0
fi
git -c user.name='github-actions[bot]' \
    -c user.email='41898282+github-actions[bot]@users.noreply.github.com' commit -m "$message"
if [[ -n ${QUANTLAB_RECOVERY_PATCH:-} ]]; then
  # Capture the exact commit before any remote operation, including a rejected push.
  git format-patch -1 --stdout HEAD > "$QUANTLAB_RECOVERY_PATCH"
fi
authorization=$(printf 'x-access-token:%s' "$QUANTLAB_PUBLISH_TOKEN" | base64 -w0)
printf '::add-mask::%s\n' "$authorization"
git_with_publication_auth() {
  GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=http.https://github.com/.extraheader \
    GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $authorization" \
    GIT_TERMINAL_PROMPT=0 timeout 20s git "$@"
}

base=$(git rev-parse HEAD^)
desired=$(git rev-parse HEAD)
for attempt in 1 2; do
  if git_with_publication_auth push origin "HEAD:$target"; then
    exit 0
  fi
  if remote=$(git_with_publication_auth ls-remote --exit-code origin "$target"); then
    actual=${remote%%$'\t'*}
    if [[ "$actual" == "$desired" ]]; then
      exit 0
    fi
    if [[ "$actual" != "$base" ]]; then
      echo "Publication conflict: $target advanced. Preserving local commit $desired." >&2
      exit 1
    fi
  fi
done
echo "Publication failed after two pushes. Preserving local commit $desired." >&2
exit 1
