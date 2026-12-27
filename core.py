"""Reusable core logic for CLI and GUI."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import config
import settings
from searchers.base import TorrentResult
from searchers import yts, piratebay, l337x, solidtorrents, limetorrents, fitgirl

MOVIE_SOURCES = [
    ("YTS", yts.search),
    ("The Pirate Bay", piratebay.search),
    ("1337x", l337x.search),
    ("SolidTorrents", solidtorrents.search),
    ("LimeTorrents", limetorrents.search),
]

GAME_SOURCES = [
    ("FitGirl", fitgirl.search),
]


@dataclass
class SearchProgress:
    source: str
    status: str  # "ok" | "error"
    count: int = 0


def search_torrents(
    query: str,
    kind: str,
    on_source: Callable[[SearchProgress], None] | None = None,
) -> list[TorrentResult]:
    sources = MOVIE_SOURCES if kind == "filme" else GAME_SOURCES
    results: list[TorrentResult] = []
    with ThreadPoolExecutor(max_workers=len(sources)) as ex:
        futures = {ex.submit(fn, query): name for name, fn in sources}
        for future in as_completed(futures):
            name = futures[future]
            try:
                found = future.result()
                results.extend(found)
                if on_source:
                    on_source(SearchProgress(source=name, status="ok", count=len(found)))
            except Exception:
                if on_source:
                    on_source(SearchProgress(source=name, status="error", count=0))
    if kind == "filme":
        results.sort(key=lambda r: r.seeders, reverse=True)
    return results


def resolve_magnet(result: TorrentResult) -> tuple[str | None, list[tuple[str, str]]]:
    """
    Resolve magnet for a result.
    Returns (magnet, choices).
    - If magnet is ready: (magnet, [])
    - If FitGirl has multiple choices: (None, [(label, magnet), ...])
    - If unresolved: (None, [])
    """
    if result.magnet:
        return result.magnet, []

    if result.source == "1337x" and result.detail_url:
        magnet = l337x.get_magnet(result.detail_url)
        if magnet:
            result.magnet = magnet
            return magnet, []

    if result.source == "FitGirl" and result.detail_url:
        magnets = fitgirl.get_all_magnets(result.detail_url)
        if not magnets:
            return None, []
        if len(magnets) == 1:
            result.magnet = magnets[0][1]
            return result.magnet, []
        return None, magnets

    return None, []


def get_download_dir(kind: str) -> str:
    return config.DOWNLOAD_DIR if kind == "filme" else config.GAMES_DOWNLOAD_DIR


def set_download_dir(kind: str, raw_path: str) -> str:
    key = "download_dir" if kind == "filme" else "games_dir"
    new_dir = str(Path(raw_path).expanduser())
    Path(new_dir).mkdir(parents=True, exist_ok=True)
    settings.save(key, new_dir)
    if kind == "filme":
        config.DOWNLOAD_DIR = new_dir
    else:
        config.GAMES_DOWNLOAD_DIR = new_dir
    return new_dir


def env_overrides_download_dir(kind: str) -> str | None:
    env_var = "TORRENT_DOWNLOAD_DIR" if kind == "filme" else "TORRENT_GAMES_DIR"
    return os.environ.get(env_var)
