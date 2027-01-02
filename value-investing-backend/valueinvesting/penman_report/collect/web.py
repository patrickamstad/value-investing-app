"""Downloads with patience: few requests per second, and a second try if a server is busy."""
import time
from collections.abc import Callable

import requests

from ..files import fail

Fetch = Callable[[str], bytes]
PAUSE = 0.15  # seconds between two requests; the SEC allows ten requests per second
TRIES = 3


class NotFound(Exception):
    """The address doesn't exist."""


def fetcher(headers: dict[str, str] | None = None) -> Fetch:
    session = requests.Session()
    session.headers.update(headers or {})

    def fetch(url: str) -> bytes:
        host = url.split("/")[2]
        for attempt in range(1, TRIES + 1):
            time.sleep(PAUSE * attempt ** 3)
            try:
                answer = session.get(url, timeout=60)
            except requests.RequestException as error:
                problem = f"no connection ({type(error).__name__})"
                continue
            if answer.status_code == 404:
                raise NotFound(url)
            if answer.ok:
                return answer.content
            problem = f"answered with status {answer.status_code}"
            if answer.status_code == 429:
                problem = "asks for a pause, because there were too many requests; wait ten minutes and repeat the command"
            if answer.status_code not in (429, 500, 502, 503, 504):
                break
        raise fail(host, problem)  # never the full address: it can contain a key

    return fetch
