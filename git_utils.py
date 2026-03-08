import requests
import os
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
