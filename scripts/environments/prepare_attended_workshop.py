"""Fetch the independently reviewed private retention action for enrolled DEV observers."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPOSITORY = "family-game-factory-lab/jems-release-dispatch-dev"
JOBS = {"dev-android-workshop": "android", "dev-household-readiness": "readiness"}


def run(env):
    workspace = Path(env["GITHUB_WORKSPACE"]).resolve(strict=True)
    probe = workspace / "probe"
    sha = env["GITHUB_SHA"]
    workflow = next((name for name in JOBS if env["GITHUB_WORKFLOW_REF"] ==
                     f"{REPOSITORY}/.github/workflows/{name}.yml@refs/heads/main"), None)
    if not (workflow and env["GITHUB_JOB"] == JOBS[workflow] and env["GITHUB_REPOSITORY"] == REPOSITORY
            and env["GITHUB_REPOSITORY_ID"] == "1475811670" and env["GITHUB_REPOSITORY_OWNER_ID"] == "357047835"
            and env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_ACTOR_ID"] == "356692244"
            and env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"] == "jzwyrzyk" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["RUNNER_ENVIRONMENT"] == "self-hosted" and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_REF_PROTECTED"] == "true" and re.fullmatch("[0-9a-f]{40}", sha)
            and sha == env["GITHUB_WORKFLOW_SHA"] == env["JEMS_WORKSHOP_CONTROLLER_SHA"]
            and re.fullmatch("[0-9a-f]{40}", env["JEMS_WORKSHOP_PROBE_SHA"])
            and probe.resolve(strict=True) == probe and Path(__file__).resolve().parents[2] == probe):
        raise ValueError("ENROLLED_WORKSHOP_REQUIRED")

    temp = Path(env["RUNNER_TEMP"]).resolve(strict=True)
    settings = {"PATH": "/usr/bin:/bin", "HOME": str(temp), "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_CONFIG_NOSYSTEM": "1"}
    def git(directory, *args, auth=None):
        return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=", *args],
                                       env={**settings, **(auth or {})}, cwd=directory, timeout=90,
                                       stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL).decode().strip()

    if git(probe, "rev-parse", "HEAD") != env["JEMS_WORKSHOP_PROBE_SHA"]:
        raise ValueError("PUBLIC_WORKSHOP_SOURCE_CHANGED")
    controller = workspace / "controller"
    controller.mkdir(mode=0o700)
    try:
        with tempfile.TemporaryDirectory(prefix="private-workshop-git-", dir=temp) as directory:
            helper = Path(directory) / "credential.py"
            helper.write_text("""#!/usr/bin/python3
import os, sys
query = dict(line.rstrip("\\n").split("=", 1) for line in sys.stdin if "=" in line)
if (sys.argv[1:] == ["get"] and query.get("protocol") == "https" and query.get("host") == "github.com"
        and query.get("path") == "family-game-factory-lab/jems-release-dispatch-dev.git"):
    print("username=x-access-token")
    print("password=" + os.environ["SOURCE_READ_TOKEN"])
""")
            helper.chmod(0o700)
            git(controller, "init", "--quiet")
            git(controller, "-c", "credential.useHttpPath=true", "-c", f"credential.helper={helper}",
                "fetch", "--no-tags", "--depth=1", "https://github.com/" + REPOSITORY + ".git", sha,
                auth={"SOURCE_READ_TOKEN": env["SOURCE_READ_TOKEN"]})
            if git(controller, "rev-parse", "FETCH_HEAD") != sha:
                raise ValueError("PRIVATE_WORKSHOP_SOURCE_CHANGED")
            git(controller, "checkout", "--quiet", "--detach", sha)
        with open(env["GITHUB_ENV"], "a") as output:
            output.write("JEMS_CREATED_CONTROLLER=1\n")
    except BaseException:
        shutil.rmtree(controller)
        raise


if __name__ == "__main__":
    try:
        run(os.environ)
    except Exception:
        sys.exit("WORKSHOP_PRIVATE_PREPARATION_HELD")
