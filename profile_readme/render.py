"""Render the profile README from the Jinja2 template."""

from pathlib import Path
from typing import Sequence

from jinja2 import Environment, StrictUndefined

from .config import TEMPLATE_PATH
from .models import ActivityItem


def render_readme(
    activity: Sequence[ActivityItem],
    template_path: Path = TEMPLATE_PATH,
) -> str:
    """Render the README template with activity data and HTML autoescaping."""
    template_source = Path(template_path).read_text(encoding="utf-8")
    environment = Environment(
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    template = environment.from_string(template_source)
    output = template.render(activity=list(activity))
    if not output.endswith("\n"):
        output += "\n"
    return output
