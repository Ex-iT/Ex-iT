"""Build a normalized, deterministic recent-activity feed from GitHub data."""

import logging
import re
from datetime import datetime, timezone
from typing import Any

from .config import Settings
from .models import ActivityItem

logger = logging.getLogger(__name__)


def parse_timestamp(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp and normalize it to UTC."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(
            timezone.utc
        )
    except ValueError:
        return None


def _repo_label(repo_name: str, user: str) -> str:
    return repo_name.replace(f"{user}/", "")


def fetch_activity(client: Any, settings: Settings) -> list[ActivityItem]:
    """Fetch, merge, filter, deduplicate, and sort recent GitHub activity."""
    entries: list[ActivityItem] = []
    seen_shas: set[str] = set()
    seen_prs: set[tuple[str, int]] = set()

    for event in client.get_public_events():
        if not isinstance(event, dict):
            continue
        event_type = event.get("type")
        timestamp = parse_timestamp(event.get("created_at"))
        repo = event.get("repo")
        repo_name = repo.get("name") if isinstance(repo, dict) else None
        if timestamp is None or not isinstance(repo_name, str):
            continue

        payload = event.get("payload")
        if not isinstance(payload, dict):
            continue

        if event_type == "PushEvent":
            sha = payload.get("head")
            if not isinstance(sha, str) or not sha or sha in seen_shas:
                continue
            message = client.get_commit_message(repo_name, sha)
            if not message or message.startswith("Merge"):
                continue
            entries.append(
                ActivityItem(
                    timestamp=timestamp,
                    kind="commit",
                    repo=repo_name,
                    repo_label=_repo_label(repo_name, settings.user),
                    title=message,
                    url=f"{settings.github_url}/{repo_name}/commit/{sha}",
                    sha=sha,
                )
            )
            seen_shas.add(sha)

        elif event_type == "PullRequestEvent":
            if payload.get("action") != "merged":
                continue
            number = payload.get("number")
            if not isinstance(number, int) or isinstance(number, bool):
                continue
            key = (repo_name, number)
            if key in seen_prs:
                continue
            title = client.get_pr_title(repo_name, number)
            entries.append(
                ActivityItem(
                    timestamp=timestamp,
                    kind="pr",
                    repo=repo_name,
                    repo_label=_repo_label(repo_name, settings.user),
                    title=f"Merged PR #{number}: {title}",
                    url=f"{settings.github_url}/{repo_name}/pull/{number}",
                    pr_number=number,
                )
            )
            seen_prs.add(key)

    for item in client.get_recent_commits():
        if not isinstance(item, dict):
            continue
        try:
            repository = item["repository"]
            commit = item["commit"]
            repo_name = repository["full_name"]
            sha = item["sha"]
            message = commit["message"]
            timestamp = parse_timestamp(commit["committer"]["date"])
        except (KeyError, TypeError):
            logger.warning("Skipping malformed commit search result")
            continue
        if (
            not isinstance(repo_name, str)
            or not isinstance(sha, str)
            or not isinstance(message, str)
            or not message
            or timestamp is None
        ):
            continue
        if repo_name in settings.ignored_repos:
            continue
        title = message.splitlines()[0]
        if not title or title.startswith("Merge"):
            continue
        if sha in seen_shas:
            continue
        if any(
            repo == repo_name and re.search(rf"\(#{number}\)$", title)
            for repo, number in seen_prs
        ):
            continue
        entries.append(
            ActivityItem(
                timestamp=timestamp,
                kind="commit",
                repo=repo_name,
                repo_label=_repo_label(repo_name, settings.user),
                title=title,
                url=f"{settings.github_url}/{repo_name}/commit/{sha}",
                sha=sha,
            )
        )
        seen_shas.add(sha)

    entries.sort(key=lambda entry: entry.sort_key(), reverse=True)
    return entries[: settings.max_entries]
