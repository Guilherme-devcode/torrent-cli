#!/usr/bin/env python3
"""
torrent-cli — busca e baixa filmes e jogos via torrent direto no terminal.
Filmes: YTS · The Pirate Bay · 1337x · SolidTorrents · LimeTorrents
Jogos:  FitGirl Repacks
"""

from pathlib import Path

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.prompt import Prompt
from rich.table import Table
from rich.text import Text

import config
from core import (
    env_overrides_download_dir,
    get_download_dir,
    resolve_magnet,
    search_torrents,
    set_download_dir,
)
from downloader import download
from searchers.base import TorrentResult

console = Console()

_SEEDS_THRESHOLD_HIGH = 100
_SEEDS_THRESHOLD_MED = 10


def _banner() -> None:
    title = Text("TORRENT-CLI", style="bold cyan", justify="center")
    subtitle = Text(
        "Filmes · YTS · TPB · 1337x · Solid · Lime   |   Jogos · FitGirl Repacks",
        style="dim",
        justify="center",
    )
    console.print()
    console.print(Panel.fit(title, border_style="cyan"))
    console.print(subtitle)
    console.print()


def _pick_mode() -> str:
    """Show mode selection menu and return 'filme' or 'jogo'."""
    console.print(
        Panel(
            "[bold cyan][F][/bold cyan] Filme / Série\n"
            "[bold magenta][J][/bold magenta] Jogo [dim](FitGirl Repacks)[/dim]",
            title="[bold]O que deseja buscar?[/bold]",
            border_style="dim",
            expand=False,
        )
    )
    while True:
        raw = Prompt.ask(
            "[bold]Modo[/bold] [dim]· 'q' para sair[/dim]",
            default="f",
        ).strip().lower()

        if raw in ("q", "sair", "exit", "quit"):
            raise SystemExit(0)
        if raw in ("f", "filme", "filmes", "movie", "movies"):
            return "filme"
        if raw in ("j", "jogo", "jogos", "game", "games"):
            return "jogo"

        console.print("[red]Digite 'f' para filme ou 'j' para jogo[/red]")


def _search_all(query: str, kind: str) -> list[TorrentResult]:
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=True,
        console=console,
    ) as prog:
        prog.add_task(f"[cyan]Buscando: [bold]{query}[/bold]", total=None)
        results = search_torrents(
            query,
            kind,
            on_source=lambda p: prog.console.print(
                f"  {p.source}: {'[green]✓[/green] ' + str(p.count) + ' resultado(s)' if p.status == 'ok' else '[red]✗ erro[/red]'}"
            ),
        )
    return results


def _seeds_color(n: int) -> str:
    if n >= _SEEDS_THRESHOLD_HIGH:
        return "bright_green"
    if n >= _SEEDS_THRESHOLD_MED:
        return "green"
    if n > 0:
        return "yellow"
    return "red"


def _display_movie_results(results: list[TorrentResult], query: str) -> None:
    if not results:
        console.print(f"\n[red]Nenhum resultado para:[/red] [bold]{query}[/bold]")
        return

    table = Table(
        title=f"Filmes: [bold cyan]{query}[/bold cyan]",
        box=box.ROUNDED,
        border_style="blue",
        header_style="bold magenta",
        show_lines=False,
        expand=False,
    )
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Título", min_width=28, max_width=52, no_wrap=True)
    table.add_column("Qualidade", style="cyan", width=11)
    table.add_column("Tamanho", style="yellow", width=10)
    table.add_column("Seeds", width=7, justify="right")
    table.add_column("Peers", style="red", width=7, justify="right")
    table.add_column("IMDB", style="yellow", width=5)
    table.add_column("Fonte", style="blue", width=7)

    for i, r in enumerate(results, 1):
        color = _seeds_color(r.seeders)
        seeds_cell = f"[{color}]{r.seeders}[/{color}]"
        rating = f"{r.imdb_rating:.1f}" if r.imdb_rating else "-"
        year = f" ({r.year})" if r.year else ""
        title = (r.title[:50] + year)[:52]

        table.add_row(
            str(i),
            title,
            r.quality,
            r.size,
            seeds_cell,
            str(r.leechers),
            rating,
            r.source,
        )

    console.print()
    console.print(table)
    console.print(f"[dim]  {len(results)} resultado(s) encontrado(s)[/dim]\n")


def _display_game_results(results: list[TorrentResult], query: str) -> None:
    if not results:
        console.print(f"\n[red]Nenhum jogo encontrado para:[/red] [bold]{query}[/bold]")
        return

    table = Table(
        title=f"Jogos (FitGirl): [bold magenta]{query}[/bold magenta]",
        box=box.ROUNDED,
        border_style="magenta",
        header_style="bold cyan",
        show_lines=False,
        expand=False,
    )
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Título", min_width=36, max_width=64, no_wrap=True)
    table.add_column("Tamanho Repack", style="yellow", width=16)
    table.add_column("Fonte", style="magenta", width=9)

    for i, r in enumerate(results, 1):
        table.add_row(str(i), r.title[:64], r.size, r.source)

    console.print()
    console.print(table)
    console.print(f"[dim]  {len(results)} jogo(s) encontrado(s)[/dim]\n")


def _resolve_magnet(result: TorrentResult) -> str:
    if result.magnet:
        return result.magnet

    if result.source == "1337x" and result.detail_url:
        console.print("[dim]Buscando magnet link na página do torrent...[/dim]")
    if result.source == "FitGirl" and result.detail_url:
        console.print("[dim]Buscando magnet links na página do FitGirl...[/dim]")

    magnet, choices = resolve_magnet(result)
    if magnet:
        return magnet
    if choices:
        return _pick_fitgirl_magnet(choices)
    return ""


def _pick_fitgirl_magnet(magnets: list[tuple[str, str]]) -> str:
    """Let the user choose among multiple FitGirl magnet links."""
    console.print("\n[bold]Links de download disponíveis:[/bold]")
    for i, (label, _) in enumerate(magnets, 1):
        console.print(f"  [cyan]{i}[/cyan]. {label or 'Download'}")

    while True:
        raw = Prompt.ask(
            f"[bold]Escolha[/bold] [dim](1-{len(magnets)})[/dim]",
            default="1",
        ).strip()
        try:
            idx = int(raw) - 1
            if 0 <= idx < len(magnets):
                return magnets[idx][1]
            console.print(f"[red]Número fora do intervalo (1-{len(magnets)})[/red]")
        except ValueError:
            console.print("[red]Digite um número válido[/red]")


def _pick_result(results: list[TorrentResult]) -> TorrentResult | None:
    while True:
        raw = Prompt.ask(
            f"[bold]Escolha[/bold] [dim]número (1-{len(results)})[/dim]"
            " [dim]· 'n' nova busca · 'm' mudar modo · 'q' sair[/dim]",
            default="n",
        ).strip().lower()

        if raw in ("n", "nova", ""):
            return None
        if raw in ("m", "modo"):
            raise _ChangeModeSignal()
        if raw in ("q", "sair", "exit"):
            raise SystemExit(0)

        try:
            idx = int(raw) - 1
            if 0 <= idx < len(results):
                return results[idx]
            console.print(f"[red]Número fora do intervalo (1-{len(results)})[/red]")
        except ValueError:
            console.print("[red]Digite um número válido[/red]")


class _ChangeModeSignal(Exception):
    pass


def _change_dir(kind: str) -> None:
    """Prompt for a new download folder, persist it and apply immediately."""
    env_var = env_overrides_download_dir(kind)
    if env_var:
        console.print(
            f"[yellow]Aviso:[/yellow] a variável {'TORRENT_DOWNLOAD_DIR' if kind == 'filme' else 'TORRENT_GAMES_DIR'} está definida e vai "
            "sobrepor essa escolha na próxima vez que abrir o terminal.\n"
        )

    raw = Prompt.ask("[bold]Nova pasta de download[/bold]").strip()
    if not raw:
        return

    try:
        new_dir = set_download_dir(kind, raw)
    except OSError as e:
        console.print(f"[red]Não foi possível usar essa pasta: {e}[/red]\n")
        return

    console.print(f"[green]✓[/green] Pasta atualizada: [cyan]{new_dir}[/cyan]\n")


def _run_movie_loop() -> None:
    console.print(f"[dim]Pasta de download:[/dim] [cyan]{get_download_dir('filme')}[/cyan]")
    console.print("[dim]Altere com TORRENT_DOWNLOAD_DIR ou digite 'c'[/dim]\n")

    while True:
        query = Prompt.ask(
            "[bold blue]Filme[/bold blue] [dim](nome · 'n' nova busca · 'm' mudar modo"
            " · 'c' mudar pasta · 'q' sair)[/dim]"
        ).strip()

        if not query:
            continue
        if query.lower() in ("q", "sair", "exit", "quit"):
            console.print("\n[bold]Até logo![/bold]")
            raise SystemExit(0)
        if query.lower() in ("m", "modo"):
            raise _ChangeModeSignal()
        if query.lower() in ("c", "pasta"):
            _change_dir("filme")
            continue

        results = _search_all(query, "filme")
        _display_movie_results(results, query)

        if not results:
            continue

        selected = _pick_result(results)
        if selected is None:
            continue

        magnet = _resolve_magnet(selected)
        if not magnet:
            console.print("[red]Não foi possível obter o magnet link.[/red]")
            continue

        console.print(
            f"\n[bold green]Selecionado:[/bold green] {selected.title}"
            f" | {selected.quality} | {selected.size}"
            f" | [green]{selected.seeders}[/green] seeds"
        )
        confirm = Prompt.ask("[bold]Iniciar download?[/bold]", choices=["s", "n"], default="s")
        if confirm == "s":
            download(magnet, get_download_dir("filme"))


def _run_game_loop() -> None:
    console.print(f"[dim]Pasta de download:[/dim] [magenta]{get_download_dir('jogo')}[/magenta]")
    console.print("[dim]Altere com TORRENT_GAMES_DIR ou digite 'c'[/dim]\n")

    while True:
        query = Prompt.ask(
            "[bold magenta]Jogo[/bold magenta] [dim](nome · 'n' nova busca · 'm' mudar modo"
            " · 'c' mudar pasta · 'q' sair)[/dim]"
        ).strip()

        if not query:
            continue
        if query.lower() in ("q", "sair", "exit", "quit"):
            console.print("\n[bold]Até logo![/bold]")
            raise SystemExit(0)
        if query.lower() in ("m", "modo"):
            raise _ChangeModeSignal()
        if query.lower() in ("c", "pasta"):
            _change_dir("jogo")
            continue

        results = _search_all(query, "jogo")
        _display_game_results(results, query)

        if not results:
            continue

        selected = _pick_result(results)
        if selected is None:
            continue

        magnet = _resolve_magnet(selected)
        if not magnet:
            console.print("[red]Não foi possível obter o magnet link.[/red]")
            continue

        console.print(
            f"\n[bold green]Selecionado:[/bold green] {selected.title}"
            f" | Repack {selected.size}"
        )
        confirm = Prompt.ask("[bold]Iniciar download?[/bold]", choices=["s", "n"], default="s")
        if confirm == "s":
            download(magnet, get_download_dir("jogo"))


def main() -> None:
    import sys
    if "--gui" in sys.argv or "--interface" in sys.argv:
        from gui import main as gui_main
        gui_main()
        return

    _banner()

    mode = _pick_mode()

    while True:
        try:
            if mode == "filme":
                _run_movie_loop()
            else:
                _run_game_loop()
        except _ChangeModeSignal:
            console.print()
            mode = _pick_mode()
        except KeyboardInterrupt:
            console.print("\n\n[bold]Até logo![/bold]")
            break


if __name__ == "__main__":
    main()
