import asyncio
import hashlib
import hmac
import json
import logging
import os
import shutil
import stat
import subprocess
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlparse, urlunparse
from urllib.request import Request as URLRequest, urlopen

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

load_dotenv()

GITHUB_PAT = os.environ["GITHUB_PAT"]
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
GIT_USER_NAME = os.getenv("GIT_USER_NAME", "bumbac")
GIT_USER_EMAIL = os.getenv("GIT_USER_EMAIL", "mato.suty@gmail.com")
TOUCHED_FILE = os.getenv("TOUCHED_FILE", "touched.txt")
BOT_COMMIT_PREFIX = os.getenv("BOT_COMMIT_PREFIX", "[bot]")

app = FastAPI(title="GitHub Webhook Touch Bot")
logger = logging.getLogger("gitapp")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

_branch_locks: dict[str, asyncio.Lock] = {}


def verify_signature(payload_body: bytes, signature_header: str | None, secret: str) -> bool:
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), payload_body, hashlib.sha256).hexdigest()
    received = signature_header.removeprefix("sha256=")
    return hmac.compare_digest(expected, received)


def build_clone_url(clone_url: str, pat: str) -> str:
    parsed = urlparse(clone_url)
    authed = parsed._replace(netloc=f"x-access-token:{pat}@{parsed.hostname}")
    return urlunparse(authed)


def run_git(args: list[str], cwd: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return result


def fetch_pr_branch(pr_api_url: str, pat: str) -> str:
    req = URLRequest(pr_api_url)
    req.add_header("Authorization", f"token {pat}")
    req.add_header("Accept", "application/vnd.github.v3+json")
    with urlopen(req) as resp:
        data = json.loads(resp.read())
    return data["head"]["ref"]


def parse_pull_request_event(payload: dict) -> dict | None:
    action = payload.get("action")
    if action not in ("opened", "synchronize", "reopened"):
        return None
    pr = payload["pull_request"]
    head = pr["head"]
    base = pr["base"]
    if head["repo"]["full_name"] != base["repo"]["full_name"]:
        logger.info("Skipping fork PR %s", pr["number"])
        return None
    return {
        "action": action,
        "clone_url": head["repo"]["clone_url"],
        "branch": head["ref"],
        "pr_number": pr["number"],
        "sender": payload["sender"]["login"],
        "head_sha": head["sha"],
    }


def parse_issue_comment_event(payload: dict) -> dict | None:
    if payload.get("action") != "created":
        return None
    issue = payload.get("issue", {})
    if "pull_request" not in issue:
        return None
    comment_body = payload.get("comment", {}).get("body", "")
    if "/touch" not in comment_body:
        return None
    pr_api_url = issue["pull_request"]["url"]
    branch = fetch_pr_branch(pr_api_url, GITHUB_PAT)
    return {
        "action": "comment",
        "clone_url": payload["repository"]["clone_url"],
        "branch": branch,
        "pr_number": issue["number"],
        "sender": payload["sender"]["login"],
        "head_sha": None,
    }


def _force_remove_readonly(_func, path, _excinfo):
    os.chmod(path, stat.S_IWRITE)
    _func(path)


def clone_and_push(parsed: dict) -> dict:
    auth_url = build_clone_url(parsed["clone_url"], GITHUB_PAT)
    safe_url = parsed["clone_url"]
    branch = parsed["branch"]
    pr_number = parsed["pr_number"]
    tmp_dir = tempfile.mkdtemp(prefix="gitapp_")
    repo_dir = os.path.join(tmp_dir, "repo")

    try:
        logger.info("Cloning %s branch %s into %s", safe_url, branch, tmp_dir)
        run_git(["clone", "--single-branch", "--branch", branch, "--depth", "50", auth_url, repo_dir], tmp_dir)
        run_git(["config", "user.name", GIT_USER_NAME], repo_dir)
        run_git(["config", "user.email", GIT_USER_EMAIL], repo_dir)

        last_msg = run_git(["log", "-1", "--format=%s"], repo_dir).stdout.strip()
        if last_msg.startswith(BOT_COMMIT_PREFIX):
            logger.info("Latest commit is a bot commit, skipping to prevent loop")
            return {"status": "skipped", "reason": "bot commit detected"}

        touched_path = os.path.join(repo_dir, TOUCHED_FILE)
        now = datetime.now(timezone.utc).isoformat()
        with open(touched_path, "a") as f:
            f.write(f"{now}\n")

        run_git(["add", TOUCHED_FILE], repo_dir)
        commit_msg = f"{BOT_COMMIT_PREFIX} Touch {TOUCHED_FILE} for PR #{pr_number} at {now}"
        run_git(["commit", "-m", commit_msg], repo_dir)
        run_git(["push", "origin", branch], repo_dir)

        new_sha = run_git(["rev-parse", "HEAD"], repo_dir).stdout.strip()
        logger.info("Pushed commit %s to %s", new_sha, branch)
        return {"status": "ok", "commit": new_sha}

    except subprocess.CalledProcessError as e:
        logger.error("Git command failed: %s\nstderr: %s", e.cmd, e.stderr)
        return {"status": "error", "error": str(e), "stderr": e.stderr}
    finally:
        shutil.rmtree(tmp_dir, onerror=_force_remove_readonly)


async def _get_branch_lock(key: str) -> asyncio.Lock:
    if key not in _branch_locks:
        _branch_locks[key] = asyncio.Lock()
    return _branch_locks[key]


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/webhook")
async def webhook_handler(request: Request):
    body = await request.body()

    if not verify_signature(body, request.headers.get("X-Hub-Signature-256"), WEBHOOK_SECRET):
        return JSONResponse(status_code=401, content={"error": "invalid signature"})

    event_type = request.headers.get("X-GitHub-Event")
    payload = json.loads(body)

    if event_type == "pull_request":
        parsed = parse_pull_request_event(payload)
    elif event_type == "issue_comment":
        parsed = parse_issue_comment_event(payload)
    else:
        logger.info("Ignoring event type: %s", event_type)
        return {"status": "ignored", "event": event_type}

    if parsed is None:
        return {"status": "skipped", "reason": "event filtered out"}

    lock_key = f"{parsed['clone_url']}:{parsed['branch']}"
    lock = await _get_branch_lock(lock_key)

    async with lock:
        result = await asyncio.to_thread(clone_and_push, parsed)

    return result
