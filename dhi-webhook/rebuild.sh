#!/bin/sh
set -eu

# Run from the repository root. GitLab supplies a file path, not JSON text.
: "${TRIGGER_PAYLOAD:?Use the webhook pipeline trigger URL to provide TRIGGER_PAYLOAD}"
umask 077
event_file=$(mktemp)
container_id=
docker_config=
cleanup() {
    if [ -n "$container_id" ]; then
        docker logs "$container_id" || true
        docker rm -f "$container_id" >/dev/null 2>&1 || true
    fi
    rm -f "$event_file"
    if [ -n "$docker_config" ]; then
        rm -f "$docker_config/config.json"
        rmdir "$docker_config" || true
    fi
}
trap cleanup EXIT
python3 dhi-webhook/parse_payload.py "$TRIGGER_PAYLOAD" "$event_file"
. "$event_file"
export DHI_PUSHED_REPO DHI_PUSHED_TAG DHI_PUSHED_AT DHI_EVENT_KEY
if [ "$DHI_REBUILD" != true ]; then
    echo "Ignoring event: repository/tag not used by dhi-webhook/Dockerfile"
    exit 0
fi

: "${DHI_DOCKERHUB_USERNAME:?Set the GitLab CI/CD variable}"
: "${DHI_DOCKERHUB_TOKEN:?Set the GitLab CI/CD variable}"
docker_config=$(mktemp -d)
export DOCKER_CONFIG="$docker_config"
# Bounded wait for the DinD service to become ready.
attempt=0
until docker info >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 30 ]; then
        echo "Docker daemon unavailable; check runner privileges and TLS volumes" >&2
        exit 1
    fi
    sleep 1
done
printf '%s' "$DHI_DOCKERHUB_TOKEN" |
    docker login --username "$DHI_DOCKERHUB_USERNAME" --password-stdin

image="demo-node:dhi-webhook"
echo "Building for $DHI_EVENT_KEY"
docker build --pull --no-cache -f dhi-webhook/Dockerfile -t "$image" .
docker run --rm "$image" node --version
container_id=$(docker run -d "$image")
# No published port or runtime shell required. Validate the actual HTTP app.
docker exec "$container_id" node -e '
const assert = require("node:assert/strict");
(async () => {
  for (let attempt = 0; attempt < 30; attempt++) {
    try {
      const response = await fetch("http://127.0.0.1:3000", {
        signal: AbortSignal.timeout(1000)
      });
      assert.equal(response.status, 200);
      const body = await response.json();
      assert.equal(body.status, "ok");
      assert.equal(body.baseImage, "DHI base image (webhook rebuild)");
      assert.match(body.node, /^v26\./);
      console.log("HTTP smoke test passed", body);
      return;
    } catch (error) {
      if (attempt === 29) throw error;
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
  }
})().catch(error => { console.error(error.message); process.exit(1); });
'
