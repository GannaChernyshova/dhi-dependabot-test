"""Validate a GitLab TRIGGER_PAYLOAD file and emit only safe build variables."""

import json
from pathlib import Path
import re
import sys


DOCKERFILE = Path(__file__).with_name("Dockerfile")
REPO_PATTERN = r"[a-z0-9][a-z0-9._-]{0,254}/[a-z0-9][a-z0-9._-]{0,254}"
TAG_PATTERN = r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}"


def route(payload):
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    repository = payload.get("repository")
    push = payload.get("push_data")
    if not isinstance(repository, dict) or not isinstance(push, dict):
        raise ValueError("repository and push_data must be objects")
    repo = repository.get("repo_name")
    tag = push.get("tag")
    pushed_at = push.get("pushed_at")
    if not isinstance(repo, str) or not re.fullmatch(REPO_PATTERN, repo):
        raise ValueError("invalid repository.repo_name")
    if not isinstance(tag, str) or not re.fullmatch(TAG_PATTERN, tag):
        raise ValueError("invalid push_data.tag")
    if type(pushed_at) is not int or not 0 <= pushed_at <= 2**63 - 1:
        raise ValueError("push_data.pushed_at must be nonnegative integer epoch seconds")

    # Compare against trusted source, never the Dockerfile in the webhook body.
    references = set()
    for line in DOCKERFILE.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].upper() == "FROM":
            references.add(parts[1])
    return {
        "DHI_REBUILD": str(f"{repo}:{tag}" in references).lower(),
        "DHI_PUSHED_REPO": repo,
        "DHI_PUSHED_TAG": tag,
        "DHI_PUSHED_AT": str(pushed_at),
        "DHI_EVENT_KEY": f"{repo}:{tag}:{pushed_at}",
    }


def main():
    if len(sys.argv) != 3:
        sys.exit("Usage: python3 dhi-webhook/parse_payload.py PAYLOAD_FILE OUTPUT_FILE")
    try:
        with open(sys.argv[1], encoding="utf-8") as source:
            values = route(json.load(source))
        # All values have been restricted to shell-safe characters above.
        Path(sys.argv[2]).write_text(
            "".join(f"{key}={value}\n" for key, value in values.items())
        )
        print(f"Webhook event {values['DHI_EVENT_KEY']}; rebuild={values['DHI_REBUILD']}")
    except (OSError, ValueError, RecursionError):
        # Never print raw payloads: TRIGGER_PAYLOAD can contain the trigger token.
        sys.exit("Invalid/unreadable webhook payload or routing files")


if __name__ == "__main__":
    main()
