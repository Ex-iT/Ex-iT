#!/usr/bin/env python3
import os
from pathlib import Path
import re
import requests
from datetime import datetime, timezone

base_dir = Path(__file__).parent.resolve()
file_path = base_dir / "README.md"
user = "Ex-iT"
main_url = "https://github.com"
api_url = "https://api.github.com"


def load_dotenv(path):
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv(base_dir / ".env")
session = requests.Session()
session.headers.update({"Accept": "application/vnd.github.v3+json"})
token = os.getenv("GITHUB_TOKEN")
if token:
    session.headers["Authorization"] = f"Bearer {token}"
timeout = 15
params = {"per_page": "15"}
max_entries = 15
ignored_repos = {f"{user}/{user}"}
content = """<table>
    <tr>
        <td>
            <a href="https://stackoverflow.com/users/3351720/ex-it">
                <img alt="Profile for Ex-iT at Stack Overflow, Q&amp;A for professional and enthusiast programmers" src="https://stackoverflow.com/users/flair/3351720.png?theme=dark" />
            </a>
        </td>
        <td>
            <a href="https://steamcommunity.com/id/Ex-iT">
                <img alt="Profile for Ex-iT at Steam" src="https://steamcommunity-a.akamaihd.net/public/shared/images/header/globalheader_logo.png" />
            </a>
        </td>
        <td rowspan="2">
            <a href="https://github.com/Ex-iT/">
                <img alt="Most Used Languages" src="images/top-langs.svg" />
            </a>
        </td>
    </tr>
    <tr>
        <td>
            <a href="https://profile.hackthebox.com/profile/01a2cbf4-1743-74dd-9432-07ad47e4fe71">
                <img alt="Hack The Box :: MrBlonde" src="https://www.hackthebox.eu/badge/image/169430" />
            </a>
        </td>
        <td>
            <a href="https://tryhackme.com/p/MrBlonde/">
                <img alt="TryHackMe :: MrBlonde" src="https://tryhackme-badges.s3.amazonaws.com/MrBlonde.png" />
            </a>
        </td>
    </tr>
</table>

<h2>Recent activity</h2>

<pre>"""


def parse_timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def format_entry(timestamp, repo_name, message_html):
    repo_label = repo_name.replace(f"{user}/", "")
    repo_url = f"{main_url}/{repo_name}"
    entry = f"""
[+]─[{timestamp.strftime("%d-%m-%Y")}]▶[<a href="{repo_url}">{repo_label}</a>]
 └─ {message_html}"""
    return timestamp, entry


def get_commit_message(repo_name, sha):
    response = session.get(
        f"{api_url}/repos/{repo_name}/commits/{sha}",
        timeout=timeout
    )
    if response.status_code == 200:
        return response.json()["commit"]["message"].split("\n")[0]
    return "New commit"


def get_pr_title(repo_name, number):
    response = session.get(
        f"{api_url}/repos/{repo_name}/pulls/{number}",
        timeout=timeout
    )
    if response.status_code == 200:
        return response.json()["title"]
    return f"Pull request #{number}"


def pushMessage(event):
    timestamp = parse_timestamp(event["created_at"])
    repo_name = event["repo"]["name"]
    sha = event["payload"]["head"]
    commit_message = get_commit_message(repo_name, sha)
    if commit_message.startswith("Merge"):
        return None
    message_html = f'<a href="{main_url}/{repo_name}/commit/{sha}">{commit_message}</a>'
    return format_entry(timestamp, repo_name, message_html)


def pullRequestMessage(event):
    payload = event["payload"]
    if payload.get("action") != "merged":
        return None
    timestamp = parse_timestamp(event["created_at"])
    repo_name = event["repo"]["name"]
    number = payload["number"]
    title = get_pr_title(repo_name, number)
    message_html = f'<a href="{main_url}/{repo_name}/pull/{number}">Merged PR #{number}: {title}</a>'
    return format_entry(timestamp, repo_name, message_html)


def get_recent_commits():
    response = session.get(
        f"{api_url}/search/commits",
        params={
            "q": f"author:{user}",
            "sort": "committer-date",
            "order": "desc",
            "per_page": "30",
        },
        timeout=timeout
    )
    if response.status_code != 200:
        return []
    entries = []
    for item in response.json().get("items", []):
        repo_name = item["repository"]["full_name"]
        if repo_name in ignored_repos:
            continue
        message = item["commit"]["message"].split("\n")[0]
        if message.startswith("Merge"):
            continue
        timestamp = parse_timestamp(item["commit"]["committer"]["date"])
        sha = item["sha"]
        message_html = f'<a href="{main_url}/{repo_name}/commit/{sha}">{message}</a>'
        entries.append((sha, repo_name, message, format_entry(timestamp, repo_name, message_html)))
    return entries


if __name__ == "__main__":
    response = session.get(
        f"{api_url}/users/{user}/events/public",
        params=params,
        timeout=timeout
    )
    json_data = response.json()
    entries = []
    seen_shas = set()
    seen_prs = set()

    if isinstance(json_data, list):
        for event in json_data:
            if event["type"] == "PushEvent":
                sha = event["payload"]["head"]
                entry = pushMessage(event)
                if entry:
                    entries.append(entry)
                    seen_shas.add(sha)
            elif event["type"] == "PullRequestEvent":
                entry = pullRequestMessage(event)
                if entry:
                    entries.append(entry)
                    seen_prs.add((event["repo"]["name"], event["payload"]["number"]))

    for sha, repo_name, message, entry in get_recent_commits():
        if sha in seen_shas:
            continue
        if any(
            repo_name == repo and re.search(rf"\(#{number}\)$", message)
            for repo, number in seen_prs
        ):
            continue
        entries.append(entry)
        seen_shas.add(sha)

    if not entries:
        content += f"""
[-] No public recent activity"""
    else:
        for _, entry in sorted(entries, key=lambda item: item[0], reverse=True)[:max_entries]:
            content += entry

    content += """
</pre>"""

    file_path.open("w", encoding="utf-8").write(content)
