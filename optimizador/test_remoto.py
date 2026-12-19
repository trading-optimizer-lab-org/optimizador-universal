import json
import subprocess
import unittest
from unittest.mock import patch

from optimizador import remoto


REPO = "trading-optimizer-lab-org/demo"
ARGS = (REPO, "ci.yml", "main")
SHA = "a" * 40


class RemotoTest(unittest.TestCase):
    def setUp(self):
        stub = patch.object(remoto, "_gh")
        self.gh = stub.start()
        self.addCleanup(stub.stop)
        self.data = [
            dict(full_name=REPO, visibility="public", private=False),
            dict(ref="refs/heads/main", object=dict(type="commit", sha=SHA)),
            dict(id=19, state="active"),
            dict(workflow_run_id=72), None,
            dict(id=72, workflow_id=19, head_sha=SHA, event="workflow_dispatch",
                 head_branch="main", status="completed", conclusion="success", run_attempt=1),
        ]
        self.gh.side_effect = (json.dumps(item) for item in self.data)

    def test_success(self):
        result = remoto.ejecutar(*ARGS)
        self.assertTrue(result["ok"])
        self.assertEqual(result["url"], f"https://github.com/{REPO}/actions/runs/72")
        self.assertEqual(result["sha"], SHA)
        calls = self.gh.call_args_list
        self.assertEqual(calls[3].args[5:], (f"repos/{REPO}/actions/workflows/19/dispatches",
                                             "-X", "POST", "-f", "ref=main"))
        self.assertEqual(calls[4].args[:3], ("run", "watch", "72"))
        self.assertEqual(calls[5].args[-1], f"repos/{REPO}/actions/runs/72")

    def test_invalid_args(self):
        for args in [("otro/demo", *ARGS[1:]), (REPO, "../ci.yml", "main"),
                     (REPO, "ci.yml", "x/../y")]:
            self.assertFalse(remoto.ejecutar(*args)["ok"])
        self.gh.assert_not_called()

    def test_private(self):
        self.data[0].update(private=True, visibility="private")
        self.assertFalse(remoto.ejecutar(*ARGS)["ok"])
        self.assertEqual(self.gh.call_count, 1)

    def test_no_dispatch_id(self):
        self.data[3].clear()
        self.assertFalse(remoto.ejecutar(*ARGS)["ok"])
        self.assertEqual(self.gh.call_count, 4)

    def test_failed(self):
        self.data[-1]["conclusion"] = "failure"
        result = remoto.ejecutar(*ARGS)
        self.assertFalse(result["ok"])
        self.assertEqual(result["conclusion"], "failure")

    def test_mismatch(self):
        for key, value in (("id", 73), ("head_sha", "b" * 40), ("run_attempt", 2)):
            with self.subTest(key=key):
                data = self.data[:-1] + [{**self.data[-1], key: value}]
                self.gh.side_effect = map(json.dumps, data)
                self.assertIn("error", remoto.ejecutar(*ARGS))

    def test_watch_error_preserves_url(self):
        self.gh.side_effect = [*map(json.dumps, self.data[:4]),
                               subprocess.CalledProcessError(1, "gh")]
        result = remoto.ejecutar(*ARGS)
        self.assertFalse(result["ok"])
        self.assertTrue(result["url"].endswith("/72"))
        self.assertEqual(self.gh.call_count, 5)
