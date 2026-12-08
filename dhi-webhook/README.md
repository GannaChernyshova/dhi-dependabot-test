# Rebuild on DHI updates with a Docker Hub webhook

`dhi-webhook/Dockerfile` is the same build as `dhi/Dockerfile`, but its `FROM` lines use the major tags
(`26-alpine3.24-dev`, `26-alpine3.24`) without a digest. Dependabot doesn't watch this folder. Instead, a webhook on
the mirrored DHI repository triggers a rebuild whenever DHI pushes a new build of those tags.

```
Docker Hub mirror (demonstrationorg/dhi-node-anna)
  │  webhook POST on every tag push (includes dhi_metadata)
  ▼
relay (Cloudflare Worker, dhi-webhook/relay)
  │  POST /repos/<owner>/<repo>/dispatches  event_type=dhi-image-updated
  ▼
GitHub Actions: .github/workflows/dhi-webhook.yml
  - skips tags the Dockerfile doesn't use
  - docker build --pull --no-cache -f dhi-webhook/Dockerfile
  - smoke test, digests and DHI change summary in the job summary
```

Docker Hub webhooks can't add an `Authorization` header, and GitHub's `repository_dispatch` API requires one, so a
small relay sits in between. It checks a secret in the URL path, trims the payload, and calls GitHub.

## Setup

1. **GitHub token.** Create a fine-grained personal access token for this repository with
   **Contents: Read and write**. This permission is what `repository_dispatch` requires.

2. **Deploy the relay** (needs a Cloudflare account and `npx wrangler login`):

   ```bash
   cd dhi-webhook/relay
   # set GITHUB_REPO in wrangler.toml if you use a fork
   npx wrangler secret put GITHUB_TOKEN       # the token from step 1
   openssl rand -hex 32 | tee /dev/stderr | npx wrangler secret put WEBHOOK_SECRET
   npx wrangler deploy
   ```

   Note the worker URL, for example `https://dhi-webhook-relay.<account>.workers.dev`.

3. **Create the webhook.** In Docker Hub, open the mirrored repository (`demonstrationorg/dhi-node-anna`), select
   **Webhooks**, and add `https://dhi-webhook-relay.<account>.workers.dev/<WEBHOOK_SECRET>`.

4. **Secrets.** The workflow reuses `DHI_DOCKERHUB_USERNAME` and `DHI_DOCKERHUB_TOKEN` (Actions secrets) to pull
   the DHI images.

## Test

Run the workflow manually from the Actions tab (`workflow_dispatch` always builds), or send a fake Docker Hub
payload to the relay:

```bash
curl -X POST "https://dhi-webhook-relay.<account>.workers.dev/<WEBHOOK_SECRET>" \
  -H 'Content-Type: application/json' \
  -d '{"push_data":{"tag":"26-alpine3.24","pusher":"test","pushed_at":0},
       "repository":{"repo_name":"demonstrationorg/dhi-node-anna"}}'
```

A push for a tag that the Dockerfile doesn't use (for example `26.1.0-alpine3.24`) still starts a run, but the run
skips the build. One DHI update fires the webhook once per tag. The workflow's concurrency group keeps one build
running and at most one queued, so a burst of webhook calls doesn't start parallel builds.

Build locally the same way CI does:

```bash
docker buildx build --pull --no-cache -f dhi-webhook/Dockerfile -t demo-node:dhi-webhook .
```
