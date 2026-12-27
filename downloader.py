import re
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from rich.console import Console

import config

console = Console()

# aria2c summary lines (supports common formats), e.g.:
# [#1f3d4a 512MiB/1.2GiB(42%) CN:12 DL:3.4MiB ETA:3m20s]
# [#1f3d4a  42.3% 512MiB/1.2GiB(12) DL:3.4MiB ETA:3m20s]
_PROGRESS_RE = re.compile(
    r"\[#\S+\s+"
    r"(?:(?P<percent1>[\d.]+)%\s+)?"
    r"(?P<done>[\d.]+[^\s/]*)/(?P<total>[\d.]+[^\s(\]]*)"
    r"(?:\((?:(?P<percent2>[\d.]+)%|CN:(?P<peers_cn>\d+)|(?P<peers_paren>[^)]+))\))?"
    r"(?:\s+CN:(?P<peers_cn2>\S+))?"
    r"(?:.*?\sDL:(?P<speed>[\d.]+[^\s\]]*))?"
    r"(?:.*?\sETA:(?P<eta>[^\s\]]+))?"
)


@dataclass
class DownloadProgress:
    percent: float = 0.0
    downloaded: str = ""
    total: str = ""
    speed: str = ""
    eta: str = ""
    peers: str = ""
    status: str = "starting"  # starting|downloading|completed|cancelled|error
    message: str = ""


def _has(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def _ensure_dir(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def _with_trackers(magnet: str) -> str:
    if not config.TRACKERS:
        return magnet
    sep = "&" if "?" in magnet else "?"
    return f"{magnet}{sep}tr={config.TRACKERS}"


def parse_aria2c_progress(line: str) -> DownloadProgress | None:
    m = _PROGRESS_RE.search(line)
    if not m:
        return None
    percent = m.group("percent1") or m.group("percent2") or "0"
    peers = m.group("peers_cn") or m.group("peers_cn2") or m.group("peers_paren") or ""
    return DownloadProgress(
        percent=float(percent),
        downloaded=m.group("done"),
        total=m.group("total"),
        speed=m.group("speed") or "",
        eta=m.group("eta") or "",
        peers=peers,
        status="downloading",
    )


def download(
    magnet: str,
    download_dir: str,
    on_progress: Callable[[DownloadProgress], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> DownloadProgress:
    """
    Download a magnet. Works for CLI (no callbacks) and GUI (callbacks/cancel).
    Returns final DownloadProgress.
    """
    _ensure_dir(download_dir)
    magnet = _with_trackers(magnet)

    if _has("aria2c"):
        return _aria2c(magnet, download_dir, on_progress, cancel_event)
    if _has("transmission-cli"):
        return _run_simple(
            ["transmission-cli", f"--download-dir={download_dir}", "--dht", "--lpd", "--utp", magnet],
            download_dir,
            "transmission-cli",
            on_progress,
            cancel_event,
        )
    if _has("qbittorrent-nox"):
        return _run_simple(
            ["qbittorrent-nox", "--save-path", download_dir, magnet],
            download_dir,
            "qbittorrent-nox",
            on_progress,
            cancel_event,
        )
    msg = "Nenhum cliente torrent encontrado. Instale aria2, transmission-cli ou qbittorrent-nox."
    if on_progress:
        on_progress(DownloadProgress(status="error", message=msg))
    else:
        _no_client(magnet)
    return DownloadProgress(status="error", message=msg)


def _emit(on_progress: Callable[[DownloadProgress], None] | None, progress: DownloadProgress) -> None:
    if on_progress:
        on_progress(progress)


def _aria2c(
    magnet: str,
    download_dir: str,
    on_progress: Callable[[DownloadProgress], None] | None,
    cancel_event: threading.Event | None,
) -> DownloadProgress:
    cmd = [
        "aria2c",
        "--seed-time=0",
        "--max-connection-per-server=16",
        "--split=16",
        "--min-split-size=1M",
        f"--dir={download_dir}",
        "--console-log-level=notice",
        "--summary-interval=1",
        "--bt-enable-lpd=true",
        "--enable-dht=true",
        "--enable-peer-exchange=true",
        "--bt-save-metadata=true",
        magnet,
    ]
    if not on_progress:
        console.print(f"\n[bold green]Iniciando download com aria2c[/bold green]")
        console.print(f"[dim]Pasta: {download_dir}[/dim]\n")
        proc = subprocess.Popen(cmd)
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
            raise
        status = "completed" if proc.returncode == 0 else "error"
        return DownloadProgress(status=status, percent=100.0 if status == "completed" else 0.0)

    _emit(on_progress, DownloadProgress(status="starting", message=f"aria2c em {download_dir}"))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    last = DownloadProgress(status="downloading")
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if cancel_event and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()
                final = DownloadProgress(
                    percent=last.percent, downloaded=last.downloaded, total=last.total,
                    speed=last.speed, eta=last.eta, peers=last.peers,
                    status="cancelled", message="Download cancelado.",
                )
                _emit(on_progress, final)
                return final
            parsed = parse_aria2c_progress(line)
            if parsed:
                last = parsed
                _emit(on_progress, parsed)
        proc.wait()
    finally:
        if proc.stdout:
            proc.stdout.close()
    if proc.returncode == 0:
        final = DownloadProgress(percent=100.0, downloaded=last.total or last.downloaded, total=last.total,
                                 speed="", eta="", status="completed", message="Download concluído.")
        _emit(on_progress, final)
        return final
    final = DownloadProgress(percent=last.percent, downloaded=last.downloaded, total=last.total,
                             speed=last.speed, eta=last.eta, status="error",
                             message=f"aria2c saiu com código {proc.returncode}.")
    _emit(on_progress, final)
    return final


def _run_simple(
    cmd: list[str],
    download_dir: str,
    name: str,
    on_progress: Callable[[DownloadProgress], None] | None,
    cancel_event: threading.Event | None,
) -> DownloadProgress:
    if not on_progress:
        console.print(f"\n[bold green]Iniciando download com {name}[/bold green]")
        console.print(f"[dim]Pasta: {download_dir}[/dim]\n")
        subprocess.run(cmd)
        return DownloadProgress(status="completed")
    _emit(on_progress, DownloadProgress(status="starting", message=f"{name} em {download_dir}"))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        while proc.poll() is None:
            if cancel_event and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()
                final = DownloadProgress(status="cancelled", message="Download cancelado.")
                _emit(on_progress, final)
                return final
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                pass
        if proc.stdout:
            proc.stdout.read()
    finally:
        if proc.stdout:
            proc.stdout.close()
    status = "completed" if proc.returncode == 0 else "error"
    final = DownloadProgress(status=status, percent=100.0 if status == "completed" else 0.0,
                             message="Download concluído." if status == "completed" else f"{name} saiu com código {proc.returncode}.")
    _emit(on_progress, final)
    return final


def _no_client(magnet: str) -> None:
    console.print("\n[bold red]Nenhum cliente torrent encontrado![/bold red]")
    console.print("\nInstale um dos seguintes e rode o setup novamente:")
    console.print("  [yellow]sudo apt install aria2[/yellow]         ← recomendado")
    console.print("  [yellow]sudo apt install transmission-cli[/yellow]")
    console.print("  [yellow]sudo apt install qbittorrent-nox[/yellow]")
    console.print(f"\n[bold]Magnet link para download manual:[/bold]")
    console.print(f"[dim]{magnet}[/dim]")
