"""Configuration constants and settings for the README generator."""

from dataclasses import dataclass, field
from pathlib import Path

USER = "Ex-iT"
BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = BASE_DIR / "templates" / "README.md.j2"
DEFAULT_OUTPUT = BASE_DIR / "README.md"


@dataclass(frozen=True)
class Settings:
    """Runtime settings for fetching activity and rendering the README."""

    user: str = USER
    api_url: str = "https://api.github.com"
    github_url: str = "https://github.com"
    max_entries: int = 15
    events_per_page: int = 15
    search_per_page: int = 30
    request_timeout: float = 15.0
    max_retries: int = 3
    backoff_factor: float = 0.5
    ignored_repos: frozenset[str] = field(
        default_factory=lambda: frozenset({f"{USER}/{USER}"})
    )
