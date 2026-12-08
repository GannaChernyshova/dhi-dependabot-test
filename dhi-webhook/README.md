# Rebuild DHI tags with a direct Docker Hub → GitLab webhook

Plan: synchronize this GitHub repository into GitLab, provision a Docker runner, then point the mirror's webhook
at GitLab's built-in pipeline trigger endpoint. No Cloudflare account, relay, or GitHub dispatch token is needed.

```text
Docker Hub: demonstrationorg/dhi-node-anna
  POST on a mirrored tag push/update
    → GitLab webhook pipeline trigger URL (token in query string)
    → .gitlab-ci.yml → parse_payload.py reads the TRIGGER_PAYLOAD file
    → rebuild.sh: exact repository/tag filter → fresh build → Node + HTTP smoke tests
```

The Dockerfile uses `26-alpine3.24-dev` and `26-alpine3.24` without digests. Dependabot doesn't watch this folder.
A manual/scheduled mirror sync only causes an event if a tag actually lands or is updated in the mirrored repo.

## Webhook Setup

1. Create/import a GitLab project from `https://github.com/GannaChernyshova/dhi-dependabot-test`.
   Use **New project → Import project → GitHub** (if enabled), or **Repository by URL** with
   `https://github.com/GannaChernyshova/dhi-dependabot-test.git`. Import copies Git history, not GitHub secrets,
   runner configuration, or a continuously synchronized CI environment.
2. Ensure the target GitLab branch contains `.gitlab-ci.yml` and `dhi-webhook/` from this change.
   After merging GitHub PR #12, normally use `main`. For pre-merge testing, synchronize and use
   `dhi-webhook-rebuild` instead. Protect the selected branch and restrict who can change its CI code.
3. Keep GitHub authoritative: configure **Settings → Repository → Mirroring repositories → Pull**
   if your GitLab tier supports it (Premium/Ultimate), or establish an explicit branch synchronization process.
   Do not edit the pull mirror directly. Pull mirroring is asynchronous, not instantaneous; check its status and
   commit SHA before testing. A one-time import becomes stale. A Docker Hub trigger **does not update GitLab's
   copy of the Git repository**. Leave mirror-update pipelines off; this config only accepts `trigger` pipelines.
4. Configure the runner and variables below.
5. In GitLab **Settings → CI/CD → Pipeline trigger tokens → Add new token**, create a dedicated token with
   a description such as `Docker Hub DHI mirror`. Requires Maintainer/Owner. Copy the project's numeric ID
   from GitLab's project overview. Use a pipeline trigger token, **not** a personal access token.
6. In Docker Hub: **My Hub → demonstrationorg → dhi-node-anna → Webhooks**. Name: `gitlab-dhi-rebuild`.
   Destination (replace placeholders; use your GitLab host if self-managed):

   ```text
   https://gitlab.com/api/v4/projects/<GITLAB_PROJECT_ID>/ref/main/trigger/pipeline?token=<CI_TRIGGER_TOKEN>
   ```

   Click **Create**. The URL must be at most 255 characters. The ref is the **GitLab code branch**, not the
   Docker tag, and must exist with this CI configuration. URL-encode refs containing `/`.
   This `/ref/<ref>/trigger/pipeline` webhook endpoint preserves JSON as `TRIGGER_PAYLOAD`;
   do not substitute the plain form-data trigger endpoint. Remove/disable any old Cloudflare webhook entry.

Optional Docker Hub API equivalent (run once, not on every build; needs `curl` and `jq`):

```bash
# Supply a Docker Hub API bearer token via a secure environment, not a committed file.
# Use an API credential authorized for webhook editing:
# PAT with delete permission, or OAT with scope-webhook-edit or higher.
export GITLAB_WEBHOOK_URL='https://gitlab.com/api/v4/projects/<GITLAB_PROJECT_ID>/ref/main/trigger/pipeline?token=<CI_TRIGGER_TOKEN>'
jq -n --arg url "$GITLAB_WEBHOOK_URL" \
  '{name: "gitlab-dhi-rebuild", webhook_url: $url}' |
  curl --fail-with-body --silent --show-error --request POST \
    --header "Authorization: Bearer ${DOCKERHUB_API_BEARER_TOKEN:?Set an authorized Hub API bearer token}" \
    --header 'Content-Type: application/json' \
    --data-binary @- \
    'https://hub.docker.com/v2/repositories/demonstrationorg/dhi-node-anna/webhooks/' \
    --output /dev/null
```

The UI is the simplest setup; the webhook API route isn't listed in the current public Hub API reference.
If your Hub API credential/route is rejected, use the documented UI rather than repeatedly creating entries.

## Receiver/Relay Code

There is no custom receiver to deploy. GitLab authenticates the URL token and queues the pipeline, returning
a 2xx response when creation succeeds without waiting for a runner, image build, or smoke test.

- `parse_payload.py` reads the file path in `TRIGGER_PAYLOAD`, validates JSON objects, repository/tag syntax,
  and integer `push_data.pushed_at`. It checks `repository.repo_name:push_data.tag` against the trusted
  Dockerfile's `FROM` references. It never evaluates payload code or uses `repository.dockerfile`.
- Only `demonstrationorg/dhi-node-anna:26-alpine3.24` and `:26-alpine3.24-dev` currently rebuild.
  `latest`, patch tags, custom tags, and other repositories create a pipeline but skip building successfully.
  Docker Hub has no per-tag webhook filter. Missing/malformed routing fields fail the job after acknowledgement.
- Parsed values become `DHI_PUSHED_REPO`, `DHI_PUSHED_TAG`, `DHI_PUSHED_AT`, and `DHI_EVENT_KEY` in the build
  process. `DHI_EVENT_KEY` is `repo_name:tag:pushed_at`. The event does not override `FROM` lines.
- `rebuild.sh` logs the event key, pulls/builds from the repository root with `--pull --no-cache`, checks
  `node --version`, and tests the running app's HTTP JSON response without exposing a port.

`resource_group` serializes builds, but does **not** deduplicate deliveries. Repeating the same key safely
repeats build/test only: no image publication or deployment occurs. There is no durable deduplication store
and no exactly-once guarantee. Add durable completed-key tracking before adding non-idempotent side effects.
Both tags moving can produce two builds. Queued builds use the current tag values at build time, which can
be newer than the triggering push; `--pull --no-cache` is freshness, not an atomic two-tag snapshot.

## CI/CD Trigger Wiring

In GitLab **Settings → CI/CD → Variables**, add these separately from GitHub secrets:

| Variable | Setting |
| --- | --- |
| `DHI_DOCKERHUB_USERNAME` | Docker Hub user entitled to pull this organization's mirror; mask if supported |
| `DHI_DOCKERHUB_TOKEN` | Read-only Docker Hub access token; masked and hidden where available |

Use **Variable** type, environment scope `*`, disable variable expansion, and mark both **Protected** for a
protected target branch. If testing an unprotected branch, either protect it or use separate test credentials;
do not broadly expose production credentials. Trigger-token owner permissions must permit the selected ref.

The supplied job uses `docker:29-cli` and TLS-enabled `docker:29-dind` and installs Python 3 via `apk`.
It requires a Linux Docker-executor runner with privileged DinD and a shared `/certs/client` volume.
Example administrator-owned GitLab Runner `config.toml` fragment (not a repository CI variable):

```toml
[runners.docker]
  image = "docker:29-cli"
  privileged = true
  volumes = ["/certs/client", "/cache"]
```

Use an isolated, trusted runner; privileged DinD is not suitable for arbitrary untrusted projects.
Enable untagged jobs on that runner, or add its actual runner tags to the job (none are invented here).
If the runner is protected, the trigger ref must be protected too.
Do not mount the host Docker socket or disable TLS to bypass configuration errors.
Docker Desktop availability locally does not configure a GitLab runner.
The runner needs network access to GitLab, Docker Hub, Alpine and npm registries, and enough disk/time for builds.
The Docker 29 tags float within that major version; pin versions/digests if your runner policy requires it.

This config creates pipelines only for a pipeline-trigger-token request (`CI_PIPELINE_SOURCE=trigger`).
Push, merge request, mirror-update, and GitLab UI **Run pipeline** events are intentionally excluded.
Existing GitHub workflows continue to run on GitHub. This GitLab job builds/tests only; it does not push an image.

## Security

- Docker Hub cannot set custom headers or HMAC-sign webhooks. HTTPS + the trigger secret in the URL query
  authenticates access to GitLab, not proof that the sender is Docker Hub. Anyone holding it can queue work.
- Keep the URL/token out of source, screenshots, shell history, and logs. Never dump `TRIGGER_PAYLOAD` or
  upload it as an artifact: GitLab documents that it can include URL parameters, including the trigger token.
  Only safe parsed routing fields are printed. Do not enable `CI_DEBUG_TRACE`.
- Limit token ownership and access to Docker Hub webhook settings. In GitLab, restrict pipeline-variable
  overrides (**Settings → CI/CD → Variables → Minimum role to use pipeline variables**, preferably
  `no_one_allowed` where compatible) so callers cannot override job configuration using API variables.
  Test your instance's setting with this webhook endpoint. A leaked token can target other refs too:
  protected variables/runners and trusted branch code remain essential. Revoke/replace leaked trigger tokens.
- Payload validation happens in CI after the HTTP response; unwanted events still consume pipeline/runner setup.
  DHI's extra `dhi_metadata` can be large. GitLab rejects pipeline creation if `TRIGGER_PAYLOAD` exceeds its
  file-variable/pipeline-variable limits. Check a real DHI delivery; this direct design cannot trim Hub's body.
- `callback_url` is ignored and never fetched. Docker's current documentation marks it legacy/unsupported;
  pipeline status/alerts in GitLab, not optional legacy callbacks, are the completion signal.
  If integrating an older callback-capable system, allowlist callback destinations before posting status.
- No digest is guaranteed by the basic push fields. To audit immutable bases, resolve each tag via a registry
  lookup; DHI's per-platform metadata digests are not automatically the multi-platform index digest.

## Testing & Troubleshooting

Offline checks, from the repository root:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s dhi-webhook -p 'test_*.py' -v
sh -n dhi-webhook/rebuild.sh
event_file=$(mktemp)
python3 dhi-webhook/parse_payload.py dhi-webhook/fixtures/runtime.json "$event_file"
cat "$event_file"             # sanitized fields only, not TRIGGER_PAYLOAD
rm -f "$event_file"
docker build --pull --no-cache -f dhi-webhook/Dockerfile -t demo-node:dhi-webhook .
```

After setup, replay the included fixture **from your machine** to the real GitLab receiver:

```bash
# GITLAB_WEBHOOK_URL is secret; supply it from a secure environment.
curl --fail-with-body --silent --show-error --request POST \
  --header 'Content-Type: application/json' \
  --data-binary @dhi-webhook/fixtures/runtime.json \
  "${GITLAB_WEBHOOK_URL:?Set the webhook trigger URL}" --output /dev/null
```

No local HTTP service is needed. Repeat with `latest`/another repository to check successful skips; repeat
the same fixture to verify stable keys and safe duplicate rebuilds. Invalid JSON/missing fields should fail
CI validation (or be rejected earlier by GitLab), without leaking the payload.

For a real event, run/wait for a DHI mirror sync that actually pushes/updates a tag; a no-op sync won't fire.
For a controlled push test, use a separate writable test repo/tag and temporary webhook and expect a skip.
Do not overwrite a production hardened-image mirror merely to test a webhook.

Check Docker Hub **Webhooks → Current Webhooks → menu → View History** for delivery time and success/failure.
Then check GitLab **Build → Pipelines/Jobs** for the `trigger` source, expected code commit, sanitized event key,
match/skip decision, fresh base pulls, and both smoke tests. A successful Hub delivery means the pipeline was
accepted, **not** that the build passed.

Treat Hub retries as limited, not a durable queue; repeated failures can disable the endpoint. Monitor delivery
history and endpoint enablement. GitLab job failures after 2xx do not cause Docker Hub to retry: retry the job
or replay the saved event yourself. Configure GitLab pipeline-failure email/integration notifications and alert
on failed/stuck builds, missed expected deliveries, and repository-mirror sync failures.

Common failures:

- `400`: missing branch/CI configuration, rules exclude `trigger`, variable policy, or oversized DHI payload.
- `404`/`403`: wrong project/token type, revoked token, insufficient permission, unreachable/private GitLab host.
- Docker unavailable: runner privilege/TLS certificate volume or runner selection is wrong.
- Pull denied: protected variables unavailable on the ref, wrong credentials, or missing DHI entitlement.
- No rebuild: exact tag filter didn't match, no new/updated mirror tag, or GitLab code mirror is stale.

Official references:
[GitLab pipeline triggers and TRIGGER_PAYLOAD](https://docs.gitlab.com/ci/triggers/),
[GitLab pull mirroring](https://docs.gitlab.com/user/project/repository/mirror/pull/),
[Docker-in-Docker](https://docs.gitlab.com/ci/docker/using_docker_build/),
[Docker Hub webhooks](https://docs.docker.com/docker-hub/repos/manage/webhooks/),
[DHI mirroring/webhooks](https://docs.docker.com/dhi/how-to/mirror/#automate-syncing-with-webhooks).
