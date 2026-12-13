"""Small HTTP helpers shared by the loaders."""

from __future__ import annotations

from pathlib import Path

import httpx

USER_AGENT = "marsad-loader (+https://github.com/Fizioh/marsad)"
TIMEOUT = httpx.Timeout(30.0, read=300.0)


def make_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """Return an HTTP client with Marsad defaults. ``transport`` is for tests."""
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT,
        follow_redirects=True,
        transport=transport,
    )


def download(client: httpx.Client, url: str, dest: Path, *, force: bool = False) -> Path:
    """Stream ``url`` to ``dest``, unless ``dest`` already exists and ``force`` is False.

    The file is written to ``dest`` with a ``.part`` suffix first and renamed at the end, so
    an interrupted download never leaves a truncated file that looks complete.
    """
    if dest.exists() and not force:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    with client.stream("GET", url) as response:
        response.raise_for_status()
        with partial.open("wb") as fh:
            for chunk in response.iter_bytes(chunk_size=1 << 20):
                fh.write(chunk)
    partial.replace(dest)
    return dest
