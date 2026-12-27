# torrent-cli

CLI para buscar e baixar **filmes** e **jogos** via torrent, com **interface gráfica** (Tkinter) ou modo terminal.

| Categoria | Fontes |
|-----------|--------|
| Filmes    | YTS · The Pirate Bay · 1337x · SolidTorrents · LimeTorrents |
| Jogos     | FitGirl Repacks |

---

## Instalação

### Linux

```bash
git clone https://github.com/Guilherme-devcode/torrent-cli.git
cd torrent-cli
bash install.sh
```

Abre um novo terminal e execute:

```bash
torrent-cli        # modo terminal
torrent-cli-gui    # interface gráfica
```

> **Requisito:** Python 3.10 ou superior.
> Instale um cliente torrent caso ainda não tenha: `sudo apt install aria2`
> A interface gráfica usa Tkinter (geralmente já vem no Python). Se faltar: `sudo apt install python3-tk`

---

### Windows

1. Instale o [Python 3.10+](https://www.python.org/downloads/) — marque **"Add Python to PATH"** durante a instalação.
2. Clone ou baixe o repositório.
3. Abra o PowerShell na pasta do projeto e execute:

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

4. Abra um **novo** terminal e execute:

```cmd
torrent-cli-gui
```
(ou `torrent-cli` para o modo terminal)

> Instale o [aria2](https://github.com/aria2/aria2/releases) (extraia `aria2c.exe` e coloque no PATH) ou o [qBittorrent](https://www.qbittorrent.org/download) para realizar os downloads.

---

## Interface gráfica

Abra com:

```bash
python gui.py
# ou
torrent-cli-gui
# ou
torrent-cli --gui
```

Na janela você pode:
- Alternar entre **Filmes / Séries** e **Jogos (FitGirl)**
- Buscar e ver resultados em tabela (clique no cabeçalho para ordenar)
- Selecionar um resultado e clicar em **Baixar selecionado** (ou duplo clique)
- Acompanhar progresso (%, baixado/total, velocidade, ETA, peers)
- **Cancelar download** sem travar a janela
- Escolher e salvar a pasta de download do modo atual

Se nenhum cliente torrent estiver instalado, a GUI mostra na tela como instalar (não falha silenciosamente).

---

## Desinstalação

**Linux**
```bash
bash install.sh --uninstall
```

**Windows**
```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Uninstall
```

---

## Configuração

Na GUI, use **Escolher...** e **Salvar pasta**. No terminal, digite `c` durante a busca.
A escolha é salva em `~/.torrent-cli/settings.json` e vale para as próximas execuções.

As pastas de download também podem ser alteradas via variáveis de ambiente,
que têm prioridade sobre o valor salvo:

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `TORRENT_DOWNLOAD_DIR` | `~/Downloads/Movies` | Pasta para filmes |
| `TORRENT_GAMES_DIR` | `~/Downloads/Games` | Pasta para jogos |

**Linux / macOS**
```bash
export TORRENT_GAMES_DIR="/mnt/jogos"
torrent-cli-gui
```

**Windows**
```cmd
set TORRENT_GAMES_DIR=D:\Jogos
torrent-cli-gui
```

---

## Uso (terminal)

Ao iniciar, escolha o modo de busca:

```
┌─────────────────────────────────┐
│    O que deseja buscar?         │
│  [F] Filme / Série              │
│  [J] Jogo (FitGirl Repacks)     │
└─────────────────────────────────┘
```

Durante qualquer busca, os seguintes comandos estão disponíveis:

| Comando | Ação |
|---------|------|
| número  | Seleciona o resultado |
| `n`     | Nova busca |
| `m`     | Muda o modo (filme ↔ jogo) |
| `c`     | Muda a pasta de download |
| `q`     | Sai do programa |
