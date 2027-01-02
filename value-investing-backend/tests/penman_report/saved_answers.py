"""
Real answers of the SEC and EODHD, saved on 1 January 2027, so that tests need no internet.

To add or refresh them, run a collector with record(...) instead of its normal fetcher. To keep the
files small, we leave out: companies we don't use in the list of tickers, long texts in the data files (notes as HTML),
the addresses and managers at EODHD, and everything but the beginning of reports whose text no test needs.
"""
import gzip
import hashlib
import json
import re
from pathlib import Path

FOLDER = Path(__file__).parent / "fixtures"
TICKERS = {"GDEV", "TZOO", "LX", "AAPL", "BRK-B"}


def _file(url: str) -> Path:
    """The name of the file. The key of EODHD is part of the address, so it is removed first."""
    address, _, query = re.sub(r"^https?://", "", url).partition("?")
    host, name = address.split("/", 1)
    if host != "eodhd.com":
        name, folder = name.replace("Archives/edgar/data/", ""), FOLDER / "sec"
    else:
        query = re.sub(r"&?(api_token|fmt)=[^&]*", "", query)
        name = f"{name}_{hashlib.sha256(query.encode()).hexdigest()[:10]}"
        name, folder = name.replace("api/", ""), FOLDER / "eodhd"
    return folder / (re.sub(r"[^A-Za-z0-9.\-]+", "_", name) + ".gz")


def fetch(url: str) -> bytes:
    file = _file(url)
    assert file.exists(), f"no saved answer for {url}"
    return gzip.decompress(file.read_bytes())


def record(real_fetch):
    def _fetch(url: str) -> bytes:
        content = real_fetch(url)
        _file(url).parent.mkdir(parents=True, exist_ok=True)
        _file(url).write_bytes(gzip.compress(_smaller(url, content), 9, mtime=0))
        return content
    return _fetch


def _smaller(url: str, content: bytes) -> bytes:
    if url.endswith("company_tickers.json"):
        return json.dumps({k: v for k, v in json.loads(content).items() if v["ticker"] in TICKERS}).encode()
    if url.endswith("_htm.xml"):
        return re.sub(rb"(<[\w\-]+:\w+(?:TextBlock|Explanatory)\b[^>]*>).*?(</)", rb"\1left out\2", content, flags=re.S)
    if re.search(r"(x20f|tzoo-\d{8})\.htm$", url):
        return re.sub(rb"<ix:header>.*?</ix:header>", b"", content, flags=re.S)[:150_000]
    if "eodhd.com/api/fundamentals" in url:
        found = json.loads(content)
        for unused in ("Officers", "Description", "Address", "AddressData", "Phone", "Listings"):
            found["General"].pop(unused, None)
        return json.dumps(found).encode()
    return content
