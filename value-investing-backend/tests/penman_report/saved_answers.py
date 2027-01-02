"""
Real answers of the SEC and EODHD, saved on 1 January 2027, so that tests need no internet.

To add or refresh them, run a collector with record(...) instead of its normal fetcher. Two things are left out to keep
the files small: companies we don't use in the list of tickers, and long texts in the data files (notes as HTML).
"""
import gzip
import json
import re
from pathlib import Path

FOLDER = Path(__file__).parent / "fixtures" / "sec"
TICKERS = {"GDEV", "TZOO", "LX", "AAPL", "BRK-B"}


def _file(url: str) -> Path:
    name = re.sub(r"^https?://[^/]+/", "", url).replace("Archives/edgar/data/", "").split("?")[0]
    return FOLDER / (re.sub(r"[^A-Za-z0-9.\-]+", "_", name) + ".gz")


def fetch(url: str) -> bytes:
    file = _file(url)
    assert file.exists(), f"no saved answer for {url}"
    return gzip.decompress(file.read_bytes())


def record(real_fetch):
    def _fetch(url: str) -> bytes:
        content = real_fetch(url)
        FOLDER.mkdir(parents=True, exist_ok=True)
        _file(url).write_bytes(gzip.compress(_smaller(url, content), 9, mtime=0))
        return content
    return _fetch


def _smaller(url: str, content: bytes) -> bytes:
    if url.endswith("company_tickers.json"):
        return json.dumps({k: v for k, v in json.loads(content).items() if v["ticker"] in TICKERS}).encode()
    if url.endswith("_htm.xml"):
        return re.sub(rb"(<[\w\-]+:\w+(?:TextBlock|Explanatory)\b[^>]*>).*?(</)", rb"\1left out\2", content, flags=re.S)
    return content
