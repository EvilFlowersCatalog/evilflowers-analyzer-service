#!/usr/bin/env bash
# Exit 0 when every non-terminating pod of every Deployment in $DEPLOYMENTS (namespace $NAMESPACE, selected by
# app.kubernetes.io/name) runs the image @$DIGEST, 1 otherwise (a pod on another digest, or no pod at all).
#
#   scripts/pods-on-digest.sh            the question "is this digest already live?" (docker-publish.yml, before a restart)
#   scripts/pods-on-digest.sh --strict   the same, with ::error:: annotations (after the rollout: the digest check)
set -euo pipefail

: "${NAMESPACE:?}" "${DEPLOYMENTS:?}" "${DIGEST:?}"
strict=false
[ "${1:-}" = "--strict" ] && strict=true

error() {
  if $strict; then echo "::error::$1"; else echo "$1"; fi
}

failed=0
for deployment in $DEPLOYMENTS; do
  ids=$(kubectl -n "$NAMESPACE" get pods -l "app.kubernetes.io/name=$deployment" \
    -o go-template='{{range .items}}{{if not .metadata.deletionTimestamp}}{{range .status.containerStatuses}}{{.imageID}}{{"\n"}}{{end}}{{end}}{{end}}')
  echo "$deployment:"
  echo "$ids"
  if [ -z "$ids" ]; then
    error "no running pod of $deployment"
    failed=1
  elif echo "$ids" | grep -v -- "@${DIGEST}\$"; then
    error "a running pod of $deployment does not use ${DIGEST}"
    failed=1
  fi
done
exit "$failed"
