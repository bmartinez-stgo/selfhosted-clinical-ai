#!/usr/bin/env bash
# Build and push the six service images used in the evaluation.
#
# Usage:
#   REGISTRY=ghcr.io/<user> ./deploy/build-images.sh          # tag 1.0.0
#   REGISTRY=registry.example.org TAG=1.0.0 ./deploy/build-images.sh
#
# The Helm charts expect <REGISTRY>/<service>:<TAG>. Pass the same values to
# helm with --set image.repository=<REGISTRY>/<service> --set image.tag=<TAG>.
set -euo pipefail

: "${REGISTRY:?Set REGISTRY to a registry your cluster can pull from}"
TAG="${TAG:-1.0.0}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

SERVICES=(gateway auth document-reader ai-engine ai-diagnostic clinical-rag)

for svc in "${SERVICES[@]}"; do
  image="${REGISTRY}/${svc}:${TAG}"
  echo "==> building ${image}"
  docker build -t "${image}" "${ROOT}/services/${svc}"
  docker push "${image}"
done

echo "Done. Images pushed to ${REGISTRY} with tag ${TAG}."
