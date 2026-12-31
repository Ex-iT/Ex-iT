"""Typed data models used by the README generator."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass(frozen=True)
class ActivityItem:
    """A single entry rendered in the README recent-activity feed."""

    timestamp: datetime
    kind: Literal["commit", "pr"]
    repo: str
    repo_label: str
    title: str
    url: str
    sha: str | None = None
    pr_number: int | None = None

    def sort_key(self) -> tuple[datetime, str, str, int, str]:
        """Return a deterministic newest-first sort key."""
        return (
            self.timestamp,
            self.repo,
            self.sha or "",
            self.pr_number or 0,
            self.title,
        )
