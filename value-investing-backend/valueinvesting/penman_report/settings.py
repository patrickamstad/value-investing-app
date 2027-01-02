"""Settings that don't belong into the code: API keys and the contact address for the SEC."""
import os
from pathlib import Path

from dotenv import dotenv_values

from .files import fail

_APP = Path(__file__).parents[1]
# The environment comes first (Docker, Railway), then the files that already exist on the developer's computer.
_FILES = [_APP / ".env", _APP.parent / "migrations" / "quickfs_database" / ".env"]


def setting(name: str, purpose: str) -> str:
    value = os.environ.get(name)
    for file in _FILES:
        value = value or dotenv_values(file).get(name)
    if not value:
        raise fail(name, f"isn't set; it is needed {purpose}. Add it to {_FILES[0]}")
    os.environ[name] = value  # so that the log recognises and hides it
    return value
