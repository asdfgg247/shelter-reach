"""Publish ShelterReach to GitHub through the REST API.

The script is intentionally idempotent: it creates the repository only when it
does not exist, uploads or updates repository files through the Contents API,
creates the annotated release for the current version tag, and tries to attach
the installable ZIP as a release asset.

Authentication is read from the GH_TOKEN or GITHUB_TOKEN environment variable.
The token is never printed, logged or written to disk; set it in your own shell:

    PowerShell:  $env:GH_TOKEN = "..."
    Git Bash:    export GH_TOKEN="..."

Usage:
    python tests/publish_github.py [--dry-run]

The Contents API path is used because github.com (the git transport host) is not
reachable from some restricted networks while api.github.com still is.
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
OWNER = "asdfgg247"
REPO = "shelter-reach"
ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "shelter_accessibility"
INSTALL_ZIP = ROOT / "dist" / "shelter_accessibility_v1.0.0.zip"
RELEASE_NOTES = ROOT / "RELEASE_NOTES.md"


def token():
    value = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    return value.strip() if value else ""


def read_version():
    for line in (PLUGIN / "metadata.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("version="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("version not found in metadata.txt")


def request(method, url, payload=None, raw=None, content_type="application/json", auth=None):
    data = None
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "shelter-reach-release",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if auth:
        headers["Authorization"] = f"Bearer {auth}"
    if raw is not None:
        data = raw
        headers["Content-Type"] = content_type
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            body = response.read()
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"message": body.decode("utf-8", "replace")[:300]}
        return exc.code, parsed
    except urllib.error.URLError as exc:
        return 0, {"message": f"network error: {exc.reason}"}


def tracked_files():
    """Repository files, taken from git so dist and caches stay excluded."""
    try:
        output = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout
        files = [Path(ROOT, line) for line in output.splitlines() if line.strip()]
        if files:
            return files
    except Exception:
        pass
    return [
        path
        for path in sorted(ROOT.rglob("*"))
        if path.is_file()
        and ".git" not in path.parts
        and "dist" not in path.parts
        and "__pycache__" not in path.parts
        and path.suffix not in {".pyc", ".pyo"}
    ]


def ensure_repository(auth, dry_run):
    status, body = request("GET", f"{API}/repos/{OWNER}/{REPO}", auth=auth)
    if status == 200:
        print(f"repository exists: {body.get('html_url')}")
        return
    print("repository missing; creating it")
    if dry_run:
        return
    status, body = request(
        "POST",
        f"{API}/user/repos",
        payload={
            "name": REPO,
            "description": "QGIS plugin for road-network walking accessibility and shelter service-gap analysis",
            "homepage": f"https://github.com/{OWNER}/{REPO}#readme",
            "private": False,
            "has_issues": True,
            "has_wiki": False,
        },
        auth=auth,
    )
    if status not in (200, 201):
        raise RuntimeError(f"cannot create repository: {status} {body.get('message')}")
    print(f"repository created: {body.get('html_url')}")


def remote_sha(path_in_repo, auth):
    status, body = request(
        "GET", f"{API}/repos/{OWNER}/{REPO}/contents/{urllib.parse.quote(path_in_repo)}", auth=auth
    )
    if status == 200 and isinstance(body, dict):
        return body.get("sha")
    return None


def upload_files(auth, dry_run):
    files = tracked_files()
    print(f"files to upload: {len(files)}")
    if dry_run:
        for path in files:
            print(f"  would upload {path.relative_to(ROOT).as_posix()}")
        return
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        payload = {
            "message": f"Add {relative}",
            "content": base64.b64encode(path.read_bytes()).decode("ascii"),
            "branch": "main",
        }
        existing = remote_sha(relative, auth)
        if existing:
            payload["sha"] = existing
            payload["message"] = f"Update {relative}"
        status, body = request(
            "PUT",
            f"{API}/repos/{OWNER}/{REPO}/contents/{urllib.parse.quote(relative)}",
            payload=payload,
            auth=auth,
        )
        if status not in (200, 201):
            raise RuntimeError(f"upload failed for {relative}: {status} {body.get('message')}")
        print(f"  uploaded {relative}")


def ensure_release(auth, dry_run, version):
    tag = f"v{version}"
    status, body = request("GET", f"{API}/repos/{OWNER}/{REPO}/releases/tags/{tag}", auth=auth)
    if status == 200:
        print(f"release exists: {body.get('html_url')}")
        return body.get("id")
    notes = RELEASE_NOTES.read_text(encoding="utf-8") if RELEASE_NOTES.exists() else ""
    print(f"creating release {tag}")
    if dry_run:
        return None
    status, body = request(
        "POST",
        f"{API}/repos/{OWNER}/{REPO}/releases",
        payload={
            "tag_name": tag,
            "target_commitish": "main",
            "name": f"ShelterReach {version}",
            "body": notes,
            "draft": False,
            "prerelease": False,
        },
        auth=auth,
    )
    if status not in (200, 201):
        raise RuntimeError(f"cannot create release: {status} {body.get('message')}")
    print(f"release created: {body.get('html_url')}")
    return body.get("id")


def upload_asset(auth, dry_run, release_id):
    if not INSTALL_ZIP.exists():
        print("install ZIP missing; run tests/package_plugin.py first")
        return
    if dry_run or release_id is None:
        print(f"would upload asset {INSTALL_ZIP.name} ({INSTALL_ZIP.stat().st_size} bytes)")
        return
    status, body = request(
        "GET",
        f"{API}/repos/{OWNER}/{REPO}/releases/{release_id}/assets",
        auth=auth,
    )
    if status == 200 and any(a.get("name") == INSTALL_ZIP.name for a in body):
        print(f"asset already attached: {INSTALL_ZIP.name}")
        return
    status, body = request(
        "POST",
        f"{UPLOADS}/repos/{OWNER}/{REPO}/releases/{release_id}/assets?name={INSTALL_ZIP.name}",
        raw=INSTALL_ZIP.read_bytes(),
        content_type="application/zip",
        auth=auth,
    )
    if status not in (200, 201):
        print(f"asset upload failed: {status} {body.get('message')}")
        print("Upload it manually from the release page instead.")
        return
    print(f"asset uploaded: {body.get('browser_download_url')}")


def main():
    parser = argparse.ArgumentParser(description="Publish ShelterReach to GitHub")
    parser.add_argument("--dry-run", action="store_true", help="show planned actions only")
    args = parser.parse_args()

    auth = token()
    if not auth:
        print("BLOCKED: set GH_TOKEN or GITHUB_TOKEN in your environment first.")
        print("The token is read from the environment only and is never printed.")
        return 2
    status, body = request("GET", f"{API}/user", auth=auth)
    if status != 200:
        print(f"BLOCKED: token rejected ({status} {body.get('message')})")
        return 2
    login = body.get("login")
    print(f"authenticated as: {login}")
    if login != OWNER:
        print(f"WARNING: token belongs to {login}, not {OWNER}")

    version = read_version()
    print(f"plugin version: {version}")
    ensure_repository(auth, args.dry_run)
    upload_files(auth, args.dry_run)
    release_id = ensure_release(auth, args.dry_run, version)
    upload_asset(auth, args.dry_run, release_id)
    print("\nNext step: submit dist/shelter_accessibility_v1.0.0.zip at https://plugins.qgis.org/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
