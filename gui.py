#!/usr/bin/env python3
"""Tkinter GUI for torrent-cli."""

from __future__ import annotations

import queue
import shutil
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import config
from core import get_download_dir, resolve_magnet, search_torrents, set_download_dir
from downloader import DownloadProgress, download
from searchers.base import TorrentResult


def _client_available() -> bool:
    return any(shutil.which(cmd) for cmd in ("aria2c", "transmission-cli", "qbittorrent-nox"))


CLIENT_HELP = (
    "Nenhum cliente torrent encontrado.\n\n"
    "Instale um e tente novamente:\n"
    "• Windows: instale aria2 (aria2c.exe no PATH) ou qBittorrent\n"
    "  https://github.com/aria2/aria2/releases\n"
    "  https://www.qbittorrent.org/download\n"
    "• Linux: sudo apt install aria2\n"
    "• macOS: brew install aria2"
)


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("torrent-cli")
        self.geometry("1180x760")
        self.minsize(980, 640)
        self.configure(bg="#0f172a")

        self.kind = tk.StringVar(value="filme")
        self.query_var = tk.StringVar()
        self.dir_var = tk.StringVar(value=get_download_dir("filme"))
        self.status_var = tk.StringVar(value="Pronto para buscar.")
        self.progress_var = tk.DoubleVar(value=0.0)
        self.detail_var = tk.StringVar(value="")
        self.summary_var = tk.StringVar(value="Nenhum resultado ainda.")

        self.results: list[TorrentResult] = []
        self.selected: TorrentResult | None = None
        self.cancel_event: threading.Event | None = None
        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._busy_search = False
        self._busy_download = False
        self._sort_state: dict[str, bool] = {}

        self._setup_style()
        self._build_ui()
        self._refresh_client_banner()
        self.after(100, self._poll_queue)

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        bg = "#0b1220"
        panel = "#121a2b"
        panel2 = "#0f1726"
        fg = "#e5e7eb"
        muted = "#94a3b8"
        accent = "#22c55e"
        line = "#22314d"
        style.configure(".", background=bg, foreground=fg, fieldbackground="#0a1020", font=("Segoe UI", 10))
        style.configure("TFrame", background=bg)
        style.configure("Panel.TFrame", background=panel)
        style.configure("Inner.TFrame", background=panel2)
        style.configure("TLabel", background=bg, foreground=fg)
        style.configure("Panel.TLabel", background=panel, foreground=fg)
        style.configure("Muted.TLabel", background=bg, foreground=muted)
        style.configure("PanelMuted.TLabel", background=panel, foreground=muted)
        style.configure("Title.TLabel", background=bg, foreground="#f8fafc", font=("Segoe UI", 22, "bold"))
        style.configure("Sub.TLabel", background=bg, foreground=muted, font=("Segoe UI", 10))
        style.configure("TButton", padding=(10, 7))
        style.configure("Accent.TButton", padding=(10, 7))
        style.configure("TRadiobutton", background=panel, foreground=fg)
        style.map("TRadiobutton", background=[("active", panel)])
        style.configure("TEntry", padding=6)
        style.configure(
            "Treeview",
            background="#0a1020",
            foreground=fg,
            fieldbackground="#0a1020",
            rowheight=30,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Treeview.Heading",
            background="#18243a",
            foreground="#f3f4f6",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
        )
        style.map("Treeview", background=[("selected", "#2563eb")], foreground=[("selected", "#ffffff")])
        style.configure("Horizontal.TProgressbar", troughcolor="#1f2937", background=accent, bordercolor=line, lightcolor=accent, darkcolor=accent)

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=18)
        root.pack(fill="both", expand=True)

        header = ttk.Frame(root)
        header.pack(fill="x", pady=(0, 14))
        title_box = ttk.Frame(header)
        title_box.pack(side="left")
        ttk.Label(title_box, text="torrent-cli", style="Title.TLabel").pack(anchor="w")
        ttk.Label(title_box, text="Busque filmes e jogos, escolha um resultado e baixe sem sair da janela.", style="Sub.TLabel").pack(anchor="w", pady=(2, 0))
        self.client_badge = ttk.Label(header, text="", style="Muted.TLabel")
        self.client_badge.pack(side="right", anchor="e")

        controls = ttk.Frame(root, style="Panel.TFrame", padding=14)
        controls.pack(fill="x", pady=(0, 12))

        mode_row = ttk.Frame(controls, style="Panel.TFrame")
        mode_row.pack(fill="x", pady=(0, 10))
        ttk.Label(mode_row, text="Modo", style="Panel.TLabel").pack(side="left")
        ttk.Radiobutton(mode_row, text="Filmes / Séries", variable=self.kind, value="filme", command=self._on_mode_change).pack(side="left", padx=(14, 0))
        ttk.Radiobutton(mode_row, text="Jogos (FitGirl)", variable=self.kind, value="jogo", command=self._on_mode_change).pack(side="left", padx=(14, 0))
        ttk.Label(mode_row, textvariable=self.summary_var, style="PanelMuted.TLabel").pack(side="right")

        search_row = ttk.Frame(controls, style="Panel.TFrame")
        search_row.pack(fill="x", pady=(0, 10))
        ttk.Label(search_row, text="Busca", style="Panel.TLabel", width=8).pack(side="left")
        self.search_entry = ttk.Entry(search_row, textvariable=self.query_var)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.search_entry.bind("<Return>", lambda _e: self.start_search())
        self.search_btn = ttk.Button(search_row, text="Buscar", command=self.start_search)
        self.search_btn.pack(side="left")

        dir_row = ttk.Frame(controls, style="Panel.TFrame")
        dir_row.pack(fill="x")
        ttk.Label(dir_row, text="Pasta", style="Panel.TLabel", width=8).pack(side="left")
        self.dir_entry = ttk.Entry(dir_row, textvariable=self.dir_var)
        self.dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(dir_row, text="Escolher...", command=self.choose_dir).pack(side="left", padx=(0, 8))
        ttk.Button(dir_row, text="Salvar pasta", command=self.save_dir).pack(side="left")

        body = ttk.Frame(root)
        body.pack(fill="both", expand=True)

        table_card = ttk.Frame(body, style="Panel.TFrame", padding=10)
        table_card.pack(fill="both", expand=True)

        cols = ("title", "quality", "size", "seeds", "peers", "imdb", "source")
        self.tree = ttk.Treeview(table_card, columns=cols, show="headings", selectmode="browse")
        headings = {
            "title": ("Título", 560, "w"),
            "quality": ("Qualidade", 100, "center"),
            "size": ("Tamanho", 110, "center"),
            "seeds": ("Seeds", 80, "center"),
            "peers": ("Peers", 80, "center"),
            "imdb": ("IMDB", 70, "center"),
            "source": ("Fonte", 110, "center"),
        }
        for key, (label, width, anchor) in headings.items():
            self.tree.heading(key, text=label, command=lambda c=key: self._sort_by(c))
            self.tree.column(key, width=width, anchor=anchor, stretch=(key == "title"))
        vsb = ttk.Scrollbar(table_card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())
        self.tree.bind("<Double-1>", lambda _e: self.start_download())

        self.tree.tag_configure("good", foreground="#86efac")
        self.tree.tag_configure("mid", foreground="#fde68a")
        self.tree.tag_configure("low", foreground="#fca5a5")

        bottom = ttk.Frame(root)
        bottom.pack(fill="x", pady=(12, 0))

        info = ttk.Frame(bottom, style="Panel.TFrame", padding=12)
        info.pack(fill="x", pady=(0, 10))
        ttk.Label(info, text="Selecionado", style="PanelMuted.TLabel").pack(anchor="w")
        self.selected_label = ttk.Label(info, text="Nenhum resultado selecionado. Dê duplo clique para baixar.", style="Panel.TLabel")
        self.selected_label.pack(anchor="w", pady=(4, 0))

        progress_frame = ttk.Frame(bottom, style="Panel.TFrame", padding=12)
        progress_frame.pack(fill="x")
        top = ttk.Frame(progress_frame, style="Panel.TFrame")
        top.pack(fill="x")
        ttk.Label(top, textvariable=self.status_var, style="Panel.TLabel").pack(side="left", anchor="w")
        self.percent_label = ttk.Label(top, text="0%", style="PanelMuted.TLabel")
        self.percent_label.pack(side="right")
        self.progress = ttk.Progressbar(progress_frame, variable=self.progress_var, maximum=100)
        self.progress.pack(fill="x", pady=(8, 6))
        ttk.Label(progress_frame, textvariable=self.detail_var, style="PanelMuted.TLabel").pack(anchor="w")

        actions = ttk.Frame(bottom)
        actions.pack(fill="x", pady=(10, 0))
        self.download_btn = ttk.Button(actions, text="Baixar selecionado", command=self.start_download)
        self.download_btn.pack(side="left")
        self.cancel_btn = ttk.Button(actions, text="Cancelar download", command=self.cancel_download, state="disabled")
        self.cancel_btn.pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Limpar", command=self.clear_results).pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Sair", command=self.destroy).pack(side="right")

    def _refresh_client_banner(self) -> None:
        if _client_available():
            self.client_badge.config(text="Cliente torrent detectado")
        else:
            self.client_badge.config(text="Sem cliente torrent (aria2c/qBittorrent/transmission)")

    def _on_mode_change(self) -> None:
        self.dir_var.set(get_download_dir(self.kind.get()))
        self.clear_results()
        self.status_var.set("Modo alterado. Pronto para buscar.")
        self.summary_var.set("Nenhum resultado ainda.")

    def choose_dir(self) -> None:
        initial = self.dir_var.get().strip() or get_download_dir(self.kind.get())
        path = filedialog.askdirectory(initialdir=initial, title="Escolha a pasta de download")
        if path:
            self.dir_var.set(path)

    def save_dir(self) -> None:
        try:
            new_dir = set_download_dir(self.kind.get(), self.dir_var.get().strip())
            self.dir_var.set(new_dir)
            self.status_var.set(f"Pasta salva: {new_dir}")
        except OSError as e:
            messagebox.showerror("Pasta inválida", str(e))

    def start_search(self) -> None:
        query = self.query_var.get().strip()
        if not query:
            self.status_var.set("Digite um termo para buscar.")
            self.search_entry.focus_set()
            return
        if self._busy_search or self._busy_download:
            return
        self._busy_search = True
        self.search_btn.config(state="disabled")
        self.status_var.set(f"Buscando '{query}'...")
        self.progress_var.set(0)
        self.percent_label.config(text="0%")
        self.detail_var.set("")
        self.clear_results(keep_status=True)
        kind = self.kind.get()

        def worker() -> None:
            def on_source(p):
                self.ui_queue.put(("source", p))
            try:
                results = search_torrents(query, kind, on_source=on_source)
                self.ui_queue.put(("search_done", (query, kind, results)))
            except Exception as e:
                self.ui_queue.put(("error", ("Busca falhou", str(e))))

        threading.Thread(target=worker, daemon=True).start()

    def _on_select(self) -> None:
        sel = self.tree.selection()
        if not sel:
            self.selected = None
            self.selected_label.config(text="Nenhum resultado selecionado. Dê duplo clique para baixar.")
            return
        idx = int(sel[0])
        if 0 <= idx < len(self.results):
            self.selected = self.results[idx]
            r = self.selected
            extra = f" | {r.quality}" if r.quality and r.quality != "?" else ""
            seeds = f" | {r.seeders} seeds" if r.seeders else ""
            year = f" ({r.year})" if r.year else ""
            self.selected_label.config(text=f"{r.title}{year}{extra} | {r.size}{seeds} | {r.source}")

    def start_download(self) -> None:
        if self._busy_download or self._busy_search:
            return
        if not self.selected:
            messagebox.showinfo("Selecione um item", "Escolha um resultado para baixar.")
            return
        if not _client_available():
            self.status_var.set("Nenhum cliente torrent instalado.")
            self.detail_var.set("Instale aria2c (recomendado) ou qBittorrent/transmission para baixar.")
            messagebox.showwarning("Cliente torrent não encontrado", CLIENT_HELP)
            return

        result = self.selected
        kind = self.kind.get()
        download_dir = self.dir_var.get().strip() or get_download_dir(kind)
        self._busy_download = True
        self.download_btn.config(state="disabled")
        self.cancel_btn.config(state="normal")
        self.search_btn.config(state="disabled")
        self.status_var.set("Resolvendo magnet link...")
        self.progress_var.set(0)
        self.percent_label.config(text="0%")
        self.detail_var.set("")
        self.cancel_event = threading.Event()

        def worker() -> None:
            try:
                magnet, choices = resolve_magnet(result)
                if choices:
                    self.ui_queue.put(("choose_magnet", (result, choices, download_dir)))
                    return
                if not magnet:
                    self.ui_queue.put(("error", ("Magnet não encontrado", "Não foi possível obter o magnet link para este item.")))
                    return
                self._run_download(magnet, download_dir)
            except Exception as e:
                self.ui_queue.put(("error", ("Erro ao preparar download", str(e))))

        threading.Thread(target=worker, daemon=True).start()

    def _run_download(self, magnet: str, download_dir: str) -> None:
        def worker() -> None:
            try:
                final = download(
                    magnet,
                    download_dir,
                    on_progress=lambda p: self.ui_queue.put(("progress", p)),
                    cancel_event=self.cancel_event,
                )
                self.ui_queue.put(("download_done", final))
            except Exception as e:
                self.ui_queue.put(("error", ("Download falhou", str(e))))

        threading.Thread(target=worker, daemon=True).start()

    def cancel_download(self) -> None:
        if self.cancel_event and not self.cancel_event.is_set():
            self.cancel_event.set()
            self.status_var.set("Cancelando download...")
            self.detail_var.set("Aguardando o cliente torrent encerrar.")

    def clear_results(self, keep_status: bool = False) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.results = []
        self.selected = None
        self.selected_label.config(text="Nenhum resultado selecionado. Dê duplo clique para baixar.")
        if not keep_status:
            self.status_var.set("Pronto para buscar.")
            self.progress_var.set(0)
            self.percent_label.config(text="0%")
            self.detail_var.set("")
            self.summary_var.set("Nenhum resultado ainda.")

    def _ask_magnet_choice(self, choices: list[tuple[str, str]]) -> str | None:
        win = tk.Toplevel(self)
        win.title("Escolher link")
        win.geometry("760x420")
        win.configure(bg="#121a2b")
        win.transient(self)
        win.grab_set()

        frame = ttk.Frame(win, style="Panel.TFrame", padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Este repack tem vários links. Escolha um:", style="Panel.TLabel").pack(anchor="w", pady=(0, 8))
        lb = tk.Listbox(frame, bg="#0a1020", fg="#e5e7eb", selectbackground="#2563eb", activestyle="none", height=14, borderwidth=0, highlightthickness=1, highlightbackground="#22314d")
        for label, _magnet in choices:
            lb.insert("end", label or "Download")
        lb.pack(fill="both", expand=True, pady=(0, 12))
        lb.selection_set(0)
        lb.bind("<Double-1>", lambda _e: confirm())

        chosen: dict[str, str | None] = {"magnet": None}

        def confirm() -> None:
            sel = lb.curselection()
            if not sel:
                return
            chosen["magnet"] = choices[int(sel[0])][1]
            win.destroy()

        def cancel() -> None:
            win.destroy()

        btns = ttk.Frame(frame, style="Panel.TFrame")
        btns.pack(fill="x")
        ttk.Button(btns, text="Baixar", command=confirm).pack(side="left")
        ttk.Button(btns, text="Cancelar", command=cancel).pack(side="left", padx=(8, 0))
        win.protocol("WM_DELETE_WINDOW", cancel)
        win.wait_window()
        return chosen["magnet"]

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                self._handle_event(kind, payload)
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def _handle_event(self, kind: str, payload: object) -> None:
        if kind == "source":
            p = payload
            if getattr(p, "status") == "ok":
                self.status_var.set(f"Fonte {p.source}: {p.count} resultado(s)")
            else:
                self.status_var.set(f"Fonte {p.source}: erro (continuando)")
        elif kind == "search_done":
            query, kind_name, results = payload  # type: ignore[misc]
            assert isinstance(results, list)
            self.results = results
            self._populate_results(results)
            self._busy_search = False
            self._sync_action_buttons()
            mode_label = "jogo(s)" if kind_name == "jogo" else "resultado(s)"
            if results:
                self.status_var.set(f"{len(results)} {mode_label} para '{query}'.")
                self.summary_var.set(f"{len(results)} {mode_label}")
            else:
                self.status_var.set(f"Nenhum resultado para '{query}'.")
                self.summary_var.set("0 resultados")
                self.detail_var.set("Tente outro termo, verifique a conexão ou troque o modo.")
        elif kind == "choose_magnet":
            result, choices, download_dir = payload  # type: ignore[misc]
            magnet = self._ask_magnet_choice(choices)
            if not magnet:
                self._busy_download = False
                self._sync_action_buttons()
                self.status_var.set("Download cancelado antes de iniciar.")
                self.detail_var.set("")
                self.cancel_event = None
                return
            result.magnet = magnet
            self.status_var.set("Iniciando download...")
            self._run_download(magnet, download_dir)
        elif kind == "progress":
            p = payload
            assert isinstance(p, DownloadProgress)
            pct = max(0.0, min(100.0, p.percent))
            self.progress_var.set(pct)
            self.percent_label.config(text=f"{pct:.1f}%" if pct else "0%")
            if p.status == "downloading":
                self.status_var.set("Baixando...")
            elif p.message:
                self.status_var.set(p.message)
            parts = []
            if p.percent:
                parts.append(f"{p.percent:.1f}%")
            if p.downloaded or p.total:
                parts.append(f"{p.downloaded}/{p.total}".strip("/"))
            if p.speed:
                parts.append(f"DL: {p.speed}")
            if p.eta:
                parts.append(f"ETA: {p.eta}")
            if p.peers:
                parts.append(f"Peers: {p.peers}")
            if p.message and p.status != "downloading":
                parts.append(p.message)
            self.detail_var.set("  |  ".join(parts))
        elif kind == "download_done":
            p = payload
            assert isinstance(p, DownloadProgress)
            self._busy_download = False
            self.cancel_event = None
            self._sync_action_buttons()
            if p.status == "completed":
                self.progress_var.set(100.0)
                self.percent_label.config(text="100%")
                self.status_var.set("Download concluído.")
            elif p.status == "cancelled":
                self.status_var.set("Download cancelado.")
            else:
                self.status_var.set("Erro no download.")
                if p.message:
                    messagebox.showerror("Erro no download", p.message)
            if p.message:
                self.detail_var.set((self.detail_var.get() + ("  |  " if self.detail_var.get() else "") + p.message).strip(" |"))
        elif kind == "error":
            title, msg = payload if isinstance(payload, tuple) else ("Erro", str(payload))
            was_download = self._busy_download
            self._busy_search = False
            self._busy_download = False
            self.cancel_event = None
            self._sync_action_buttons()
            self.status_var.set("Erro.")
            self.detail_var.set(str(msg))
            if not was_download:
                self.summary_var.set("Erro na busca")
            messagebox.showerror(str(title), str(msg))

    def _sync_action_buttons(self) -> None:
        busy = self._busy_search or self._busy_download
        self.search_btn.config(state="disabled" if busy else "normal")
        self.download_btn.config(state="disabled" if busy else "normal")
        self.cancel_btn.config(state="normal" if self._busy_download else "disabled")

    def _populate_results(self, results: list[TorrentResult]) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i, r in enumerate(results):
            imdb = f"{r.imdb_rating:.1f}" if r.imdb_rating else "-"
            year = f" ({r.year})" if r.year else ""
            seeds = r.seeders or 0
            tag = "good" if seeds >= 50 else "mid" if seeds > 0 else "low"
            self.tree.insert("", "end", iid=str(i), values=(
                f"{r.title}{year}",
                r.quality or "-",
                r.size or "-",
                seeds,
                r.leechers or 0,
                imdb,
                r.source or "-",
            ), tags=(tag,))
        if results:
            first = self.tree.get_children()[0]
            self.tree.selection_set(first)
            self.tree.focus(first)
            self.tree.see(first)
            self._on_select()
        else:
            self.selected = None
            self.selected_label.config(text="Nenhum resultado selecionado. Dê duplo clique para baixar.")

    def _sort_by(self, col: str) -> None:
        reverse = not self._sort_state.get(col, False)
        self._sort_state[col] = reverse
        self._sort_state = {col: reverse}

        def key(r: TorrentResult):
            if col == "title":
                return r.title.lower()
            if col == "quality":
                return r.quality.lower()
            if col == "size":
                return _size_to_bytes(r.size)
            if col == "seeds":
                return int(r.seeders or 0)
            if col == "peers":
                return int(r.leechers or 0)
            if col == "imdb":
                return float(r.imdb_rating or 0.0)
            if col == "source":
                return r.source.lower()
            return r.title.lower()

        self.results.sort(key=key, reverse=reverse)
        self._populate_results(self.results)
        self.status_var.set(f"Ordenado por {col} ({'desc' if reverse else 'asc'}).")


def _size_to_bytes(text: str) -> float:
    t = (text or "").strip().upper().replace(",", ".")
    units = [("TB", 1024**4), ("GB", 1024**3), ("MB", 1024**2), ("KB", 1024)]
    for unit, mult in units:
        if t.endswith(unit):
            try:
                return float(t[:-len(unit)].strip()) * mult
            except ValueError:
                return 0.0
    try:
        return float(t.split()[0])
    except Exception:
        return 0.0


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
