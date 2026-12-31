"""GitHub API access with retries, graceful failures, and optional fixtures."""

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

import requests

from .config import Settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {500, 502, 503, 504}


class GitHubClient:
    """Small GitHub REST client for the endpoints used by the generator."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "Ex-iT-profile-readme",
            }
        )
        token = os.getenv("GITHUB_TOKEN")
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"

    def _get_json(
        self,
        url: str,
        params: dict[str, str] | None = None,
    ) -> dict[str, Any] | list[Any] | None:
        attempts = max(1, self.settings.max_retries + 1)
        for attempt in range(attempts):
            try:
                response = self.session.get(
                    url,
                    params=params,
                    timeout=self.settings.request_timeout,
                )
            except requests.RequestException as exc:
                if attempt + 1 < attempts:
                    delay = self.settings.backoff_factor * (2**attempt)
                    logger.warning(
                        "GitHub API request failed (%s); retrying in %.1fs",
                        exc,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                logger.warning("GitHub API request failed for %s: %s", url, exc)
                return None

            if response.status_code == 200:
                try:
                    return response.json()
                except ValueError:
                    logger.warning("GitHub API returned invalid JSON for %s", url)
                    return None

            if response.status_code in RETRYABLE_STATUS_CODES and attempt + 1 < attempts:
                delay = self.settings.backoff_factor * (2**attempt)
                logger.warning(
                    "GitHub API returned %s for %s; retrying in %.1fs",
                    response.status_code,
                    url,
                    delay,
                )
                time.sleep(delay)
                continue

            if response.status_code in {403, 429}:
                remaining = response.headers.get("X-RateLimit-Remaining")
                retry_after = response.headers.get("Retry-After")
                logger.warning(
                    "GitHub API rate limit/forbidden response (%s) for %s "
                    "(remaining=%s, retry-after=%s)",
                    response.status_code,
                    url,
                    remaining,
                    retry_after,
                )
                return None

            logger.warning(
                "GitHub API returned %s for %s; continuing without this data",
                response.status_code,
                url,
            )
            return None

        return None

    def get_public_events(self) -> list[dict[str, Any]]:
        data = self._get_json(
            f"{self.settings.api_url}/users/{self.settings.user}/events/public",
            params={"per_page": str(self.settings.events_per_page)},
        )
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        return []

    def get_recent_commits(self) -> list[dict[str, Any]]:
        data = self._get_json(
            f"{self.settings.api_url}/search/commits",
            params={
                "q": f"author:{self.settings.user}",
                "sort": "committer-date",
                "order": "desc",
                "per_page": str(self.settings.search_per_page),
            },
        )
        if isinstance(data, dict):
            items = data.get("items")
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
        return []

    def get_commit_message(self, repo_name: str, sha: str) -> str:
        data = self._get_json(
            f"{self.settings.api_url}/repos/{repo_name}/commits/{sha}"
        )
        if isinstance(data, dict):
            try:
                message = data["commit"]["message"]
                if isinstance(message, str):
                    return message.splitlines()[0] if message else "New commit"
            except (KeyError, TypeError):
                pass
        return "New commit"

    def get_pr_title(self, repo_name: str, number: int) -> str:
        data = self._get_json(
            f"{self.settings.api_url}/repos/{repo_name}/pulls/{number}"
        )
        if isinstance(data, dict):
            title = data.get("title")
            if isinstance(title, str) and title:
                return title
        return f"Pull request #{number}"


class FixtureClient:
    """Offline client backed by a local JSON fixture file.

    Supported fixture shape:
    {
      "events": [...],
      "search_commits": [...] | {"items": [...]},
      "commit_messages": {"owner/repo@sha": "message"},
      "pr_titles": {"owner/repo#number": "title"}
    }
    """

    def __init__(self, settings: Settings, fixture_path: Path) -> None:
        self.settings = settings
        data = json.loads(fixture_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Fixture JSON must be an object")
        self.data: dict[str, Any] = data

    def get_public_events(self) -> list[dict[str, Any]]:
        events = self.data.get("events", [])
        if not isinstance(events, list):
            return []
        return [item for item in events if isinstance(item, dict)]

    def get_recent_commits(self) -> list[dict[str, Any]]:
        commits = self.data.get("search_commits", [])
        if isinstance(commits, dict):
            commits = commits.get("items", [])
        if not isinstance(commits, list):
            return []
        return [item for item in commits if isinstance(item, dict)]

    def get_commit_message(self, repo_name: str, sha: str) -> str:
        messages = self.data.get("commit_messages", {})
        if isinstance(messages, dict):
            message = messages.get(f"{repo_name}@{sha}")
            if isinstance(message, str) and message:
                return message.splitlines()[0]
        return "New commit"

    def get_pr_title(self, repo_name: str, number: int) -> str:
        titles = self.data.get("pr_titles", {})
        if isinstance(titles, dict):
            title = titles.get(f"{repo_name}#{number}")
            if isinstance(title, str) and title:
                return title
        return f"Pull request #{number}"
