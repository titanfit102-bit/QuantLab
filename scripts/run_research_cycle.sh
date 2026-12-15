#!/usr/bin/env bash
set -euo pipefail

export GITHUB_SHA="$(git rev-parse HEAD)"
record_published_revision() {
  if [[ -n ${QUANTLAB_PUBLISHED_REVISION:-} ]]; then
    git rev-parse HEAD > "$QUANTLAB_PUBLISHED_REVISION"
  fi
}

record_published_revision
action="$(python3 -m scripts.research_cycle "$@")"
if [[ "$action" != none && "$action" != historical && "$action" != confirmation ]]; then
  echo "Unexpected research cycle action: $action" >&2
  exit 1
fi

bash scripts/publish_research_state.sh "Record $action cycle registration or recovery $GITHUB_RUN_ID"
record_published_revision
rm -f -- "$QUANTLAB_RECOVERY_PATCH"

status=0
case "$action" in
  historical)
    env -u QUANTLAB_PUBLISH_TOKEN python3 -m scripts.autonomous_research execute \
      --data "$RUNNER_TEMP/ql-history" || status=$?
    ;;
  confirmation)
    env -u QUANTLAB_PUBLISH_TOKEN python3 -m scripts.confirmation_release execute \
      --workspace "$RUNNER_TEMP/ql-confirmation" || status=$?
    ;;
  none)
    exit 0
    ;;
esac
bash scripts/publish_research_state.sh "Record $action cycle outcome $GITHUB_RUN_ID"
record_published_revision
rm -f -- "$QUANTLAB_RECOVERY_PATCH"
exit "$status"
