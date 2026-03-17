import requests
import os
import subprocess
import tempfile
from typing import Dict
from github import Github, GithubException
import time

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

OWNER = "langchain-ai"
REPO = "langchain"
PR_NUMBER = 34750

# --- Configuration ---
ACCESS_TOKEN = os.getenv("GITHUB_TOKEN")
REPO_NAME = f"{OWNER}/{REPO}"  # e.g., "psf/requests"

def clone_repo_to_temp(repo_url: str) -> str:
    """
    Clones a git repository into a temporary directory.
    Returns the path to the cloned repo.
    The caller is responsible for cleanup (e.g. shutil.rmtree).
    """
    tmp_dir = tempfile.mkdtemp(prefix="repo_clone_", dir="./temp_repos/")
    subprocess.run(
        ["git", "clone", "--depth", "1", repo_url, tmp_dir],
        check=True,
        capture_output=True,
        text=True,
    )
    return tmp_dir


def get_latest_prs(owner: str, repo: str, n: int = 1, token: str = None) -> list:
    """
    Fetches the latest N PRs (open + closed) from a GitHub repo.
    Returns a list of dicts, each in the same shape as get_pr_info.
    """
    gh = Github(token or GITHUB_TOKEN)
    repository = gh.get_repo(f"{owner}/{repo}")
    results = []
    for pr in repository.get_pulls(state="all", sort="created", direction="desc")[:n]:
        diff: Dict[str, str] = {}
        for f in pr.get_files():
            diff[f.filename] = f.patch if f.patch else "[No Diff/Binary File]"
        results.append({
            "pr_number": pr.number,
            "title": pr.title,
            "body": pr.body,
            "state": pr.state,
            "author": pr.user.login,
            "head_branch": pr.head.ref,
            "base_branch": pr.base.ref,
            "diff": diff,
        })
    return results


def get_pr_info(owner: str, repo: str, pr_number: int, token: str = None) -> Dict:
    """
    Fetches PR metadata and per-file diffs from GitHub.

    Returns a dict with:
      - title, body, state, author
      - head_branch, base_branch
      - diff: {filename: patch}  (patch is None for binary files)
    """
    gh = Github(token or GITHUB_TOKEN)
    repository = gh.get_repo(f"{owner}/{repo}")
    pr = repository.get_pull(pr_number)

    diff: Dict[str, str] = {}
    for f in pr.get_files():
        diff[f.filename] = f.patch if f.patch else "[No Diff/Binary File]"

    return {
        "pr_number": pr_number,
        "title": pr.title,
        "body": pr.body,
        "state": pr.state,
        "author": pr.user.login,
        "head_branch": pr.head.ref,
        "base_branch": pr.base.ref,
        "diff": diff,
    }


def get_mock_pr_data():
    """
    Generates dummy PR data in the format: {filename: git_diff_patch}
    Mimics the output of the PyGithub 'patch' attribute.
    """
    return {
        "src/auth/login.py": (
            "@@ -10,4 +10,6 @@\n"
            " def login(user, password):\n"
            "-    if user.password == password:\n"
            "+    # Added secure hashing check\n"
            "+    if hash_password(password) == user.password_hash:\n"
            "         return True"
        ),
        "requirements.txt": (
            "@@ -1,3 +1,4 @@\n"
            " flask==2.0.1\n"
            "+pyjwt==2.4.0\n"
            " requests==2.26.0"
        ),
        "README.md": (
            "@@ -20,3 +20,3 @@\n"
            " ## Installation\n"
            "-Run `pip install` to start.\n"
            "+Run `pip install -r requirements.txt` to start."
        ),
        "assets/logo.png": "[No Diff/Binary File]"
    }


# --- How to use it in your project ---
if __name__ == "__main__":
    # This simulates the dictionary you wanted
    pr_data = get_mock_pr_data()

    print(f"Retrieved {len(pr_data)} files from Mock PR.\n")

    for filename, diff in pr_data.items():
        print(f"--- FILE: {filename} ---")
        print(diff)
        print("\n")
