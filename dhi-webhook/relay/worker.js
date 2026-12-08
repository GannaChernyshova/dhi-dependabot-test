// Cloudflare Worker that relays Docker Hub webhooks to GitHub Actions.
//
// Docker Hub webhooks can't send custom headers, but the GitHub
// repository_dispatch API needs a token. The secret in the URL path
// authenticates Docker Hub; the worker holds the GitHub token.
//
// Configure:
//   vars:    GITHUB_REPO     owner/repo, e.g. GannaChernyshova/dhi-dependabot-test
//   secrets: WEBHOOK_SECRET  random string, used as the URL path
//            GITHUB_TOKEN    fine-grained PAT with Contents: read and write on GITHUB_REPO

const EVENT_TYPE = "dhi-image-updated";

export default {
  async fetch(request, env) {
    if (request.method !== "POST") {
      return new Response("Method not allowed", { status: 405 });
    }

    const secret = new URL(request.url).pathname.slice(1);
    if (!env.WEBHOOK_SECRET || !(await safeEqual(secret, env.WEBHOOK_SECRET))) {
      return new Response("Not found", { status: 404 });
    }

    let body;
    try {
      body = await request.json();
    } catch {
      return new Response("Invalid JSON", { status: 400 });
    }

    const repoName = body?.repository?.repo_name;
    const tag = body?.push_data?.tag;
    if (!repoName || !tag) {
      return new Response("Missing repository.repo_name or push_data.tag", { status: 400 });
    }

    const res = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/dispatches`, {
      method: "POST",
      headers: {
        Accept: "application/vnd.github+json",
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        "Content-Type": "application/json",
        "User-Agent": "dhi-webhook-relay",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({
        event_type: EVENT_TYPE,
        client_payload: {
          repo_name: repoName,
          tag,
          pushed_at: body.push_data.pushed_at,
          pusher: body.push_data.pusher,
          dhi_changes: summarizeDhiMetadata(body.dhi_metadata),
        },
      }),
    });

    if (!res.ok) {
      console.error(`GitHub dispatch failed: ${res.status} ${await res.text()}`);
      return new Response("Dispatch failed", { status: 502 });
    }
    return new Response("Dispatched", { status: 200 });
  },
};

// dhi_metadata is keyed by per-platform digest and can be large; GitHub caps
// client_payload size, so forward only a compact summary per platform.
function summarizeDhiMetadata(meta) {
  if (!meta || typeof meta !== "object") return [];
  return Object.entries(meta).map(([digest, m]) => ({
    digest,
    change_categories: m?.change_categories ?? [],
    previous_digest: m?.previous_version?.digest,
    cves_fixed: (m?.changes?.vulnerabilities_fixed ?? []).map((v) => v.cve_id).slice(0, 50),
    packages_updated: (m?.changes?.packages_updated ?? []).length,
  }));
}

async function safeEqual(a, b) {
  const enc = new TextEncoder();
  const [ha, hb] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(a)),
    crypto.subtle.digest("SHA-256", enc.encode(b)),
  ]);
  return crypto.subtle.timingSafeEqual(ha, hb);
}
