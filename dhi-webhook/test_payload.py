"""Offline fixture checks; no Docker Hub or GitLab calls."""

import copy
import json
from pathlib import Path
import unittest

from parse_payload import route


FIXTURE = json.loads(Path(__file__).with_name("fixtures").joinpath("runtime.json").read_text())


class PayloadTests(unittest.TestCase):
    def test_used_tags(self):
        for tag in ("26-alpine3.24", "26-alpine3.24-dev"):
            with self.subTest(tag=tag):
                payload = copy.deepcopy(FIXTURE)
                payload["push_data"]["tag"] = tag
                values = route(payload)
                self.assertEqual(values["DHI_REBUILD"], "true")
                self.assertEqual(values["DHI_PUSHED_TAG"], tag)
                self.assertEqual(
                    values["DHI_EVENT_KEY"],
                    f"demonstrationorg/dhi-node-anna:{tag}:1800000000",
                )

    def test_unused_tags_and_repository(self):
        for tag in ("latest", "26.1.0-alpine3.24", "26-alpine-dev_tools", "26-alpine3.24-dhi"):
            with self.subTest(tag=tag):
                payload = copy.deepcopy(FIXTURE)
                payload["push_data"]["tag"] = tag
                self.assertEqual(route(payload)["DHI_REBUILD"], "false")
        payload = copy.deepcopy(FIXTURE)
        payload["repository"]["repo_name"] = "other-org/dhi-node-anna"
        self.assertEqual(route(payload)["DHI_REBUILD"], "false")

    def test_invalid_payloads(self):
        for payload in (None, [], {}, {"repository": [], "push_data": {}}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                route(payload)
        for section, field, value in (
            ("repository", "repo_name", None),
            ("repository", "repo_name", "org/repo\nEVIL=true"),
            ("push_data", "tag", "$(touch /tmp/injected)"),
            ("push_data", "tag", "26-alpine3.24\nEVIL=true"),
            ("push_data", "tag", ""),
            ("push_data", "pushed_at", None),
            ("push_data", "pushed_at", True),
            ("push_data", "pushed_at", "1800000000"),
            ("push_data", "pushed_at", -1),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                payload = copy.deepcopy(FIXTURE)
                payload[section][field] = value
                route(payload)

    def test_ignores_extra_fields_and_duplicate_keys_are_stable(self):
        payload = copy.deepcopy(FIXTURE)
        payload["token"] = "not-a-real-token"
        payload["callback_url"] = "https://example.invalid/never-call"
        payload["repository"]["dockerfile"] = "FROM other-org/dhi-node-anna:latest"
        payload["dhi_metadata"] = {"irrelevant": {}}
        self.assertEqual(route(payload), route(FIXTURE))
        payload["push_data"]["pushed_at"] += 1
        self.assertNotEqual(route(payload)["DHI_EVENT_KEY"], route(FIXTURE)["DHI_EVENT_KEY"])


if __name__ == "__main__":
    unittest.main()
