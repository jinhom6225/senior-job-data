"""Text-based checks of the GitHub Actions workflows (no yaml dependency)."""
import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
FILES = ("build-jobs.yml", "keepalive.yml")


def read(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


class WorkflowRules(unittest.TestCase):
    def test_files_exist(self):
        for name in FILES:
            self.assertTrue((WORKFLOWS / name).is_file(), name)

    def test_actions_pinned_by_sha(self):
        for name in FILES:
            uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)", read(name), re.M)
            for ref in uses:
                self.assertRegex(ref, r"@[0-9a-f]{40}$", f"{name}: {ref}")

    def test_checkout_no_persisted_credentials(self):
        text = read("build-jobs.yml")
        blocks = re.findall(r"uses: actions/checkout@.*?(?=\n\s*- |\Z)", text, re.S)
        self.assertTrue(blocks)
        for block in blocks:
            self.assertIn("persist-credentials: false", block)

    def test_schedule(self):
        text = read("build-jobs.yml")
        self.assertIn('"17 21 * * *"', text)
        self.assertIn('"17 3,9 * * *"', text)

    def test_no_shell_tracing(self):
        for name in FILES:
            text = read(name)
            self.assertNotIn("set -x", text)
            self.assertNotIn("xtrace", text)

    def test_key_only_from_secret(self):
        for name in FILES:
            for line in read(name).splitlines():
                if "DATA_GO_KR_API_KEY" in line and not line.lstrip().startswith("#"):
                    ok = "secrets.DATA_GO_KR_API_KEY" in line or re.match(
                        r"\s*(DATA_GO_KR_API_KEY: \$\{\{ secrets\.DATA_GO_KR_API_KEY \}\}$"
                        r"|if \[ -z \"\$DATA_GO_KR_API_KEY\" \]; then$"
                        r'|echo "::error::Repository secret DATA_GO_KR_API_KEY is not set\. )', line
                    )
                    self.assertTrue(ok, f"{name}: {line}")

    def test_permissions_default_empty_and_minimal(self):
        for name in FILES:
            text = read(name)
            self.assertRegex(text, r"(?m)^permissions: \{\}$", name)
            self.assertNotIn("write-all", text)
        self.assertIn("contents: write", read("build-jobs.yml"))
        self.assertIn("actions: write", read("keepalive.yml"))

    def test_python_isolated_mode(self):
        text = read("build-jobs.yml")
        self.assertIn("python -I scripts/build_jobs.py", text)
        self.assertIn("python -I -m unittest discover -s tests", text)

    def test_telegram_rules(self):
        text = read("build-jobs.yml")
        self.assertIn("senior-job-data", text)
        self.assertIn("github.event.schedule == '17 21 * * *'", text)
        self.assertIn("workflow_dispatch", text)
        self.assertIn("force_fail", text)
        self.assertIn("::warning::", text)

    def test_telegram_step_runs_always(self):
        text = read("build-jobs.yml")
        steps = re.split(r"\n\s*- name: ", text)
        telegram = [s for s in steps if "TELEGRAM_BOT_TOKEN" in s and "api.telegram.org" in s]
        self.assertTrue(telegram)
        for step in telegram:
            cond = re.search(r"(?s)\bif:\s*(.*?)\n\s*env:", step)
            self.assertIsNotNone(cond)
            self.assertIn("always()", cond.group(1))

    def test_push_uses_token_url_not_persisted_credentials(self):
        text = read("build-jobs.yml")
        self.assertIn("x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git", text)
        self.assertIn("docs/jobs_v1.json cache/details_v1.json", text)

    def test_keepalive_targets(self):
        text = read("keepalive.yml")
        self.assertIn("build-jobs.yml keepalive.yml", text)
        self.assertRegex(text, r'cron: "\d+ \d+ \* \* 1"')


if __name__ == "__main__":
    unittest.main()
