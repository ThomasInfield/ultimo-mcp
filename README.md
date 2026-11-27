# ultimo-mcp

[![CI](https://github.com/ThomasInfield/ultimo-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/ThomasInfield/ultimo-mcp/actions/workflows/ci.yml)

MCP server for the [Ultimo](https://www.ultimo.com) REST API. Lets Claude Code, Codex
or any other MCP client read and create Ultimo **jobs** (tickets / work orders) and read
lookup tables. Writing is off by default.

Works on **Windows 11, macOS and Linux** and runs straight from GitHub with
[`uvx`](https://docs.astral.sh/uv/): no clone, no manual install.

## Tools

| Tool | Type | What it does |
|---|---|---|
| `ultimo_info` | read | Configured instance, write mode, job defaults, connectivity check |
| `ultimo_list_jobs` | read | List jobs with filter / select / orderby / paging |
| `ultimo_get_job` | read | One job by Id, all properties |
| `ultimo_list_objects` | read | List any entity the key may read (`WorkOrderType`, `Priority`, `SkillCategory`, `Department`, `Employee`, ...) |
| `ultimo_get_object` | read | One object of any entity by Id |
| `ultimo_create_job` | write | Create a job (`POST /object/Job`) |
| `ultimo_update_job` | write | Update job properties (`PATCH /object/Job('<id>')`), e.g. status |

Write tools only work with `ULTIMO_ALLOW_WRITE=1`.

## Setup

The commands below are the same on every OS unless a section says otherwise. Run them in
a terminal: Terminal (macOS), any shell (Linux), or PowerShell / Windows Terminal (Windows).

### 1. Get an API key in Ultimo

An Ultimo application manager creates the key in the Ultimo Configuration Tool
(*API keys*). Per key, check:

- **Resources**: `Job` (read, and insert/update if you want to write), plus the lookup
  entities you need (`WorkOrderType`, `Priority`, `SkillCategory`, `Department`, `Employee`, `Site`).
- **Expiration date**: keys expire, plan a renewal.
- Copy the **API key secret**.

Note: per the Ultimo docs, insert/update via the REST API is available for cloud (Azure) environments.

### 2. Install uv and Git (once)

**Windows** (PowerShell):

```powershell
winget install --id=astral-sh.uv -e
winget install --id=Git.Git -e
```

Close and reopen the terminal afterwards so `uvx` and `git` are on the PATH.

**macOS**:

```bash
brew install uv          # or: curl -LsSf https://astral.sh/uv/install.sh | sh
xcode-select --install   # only if `git --version` says Git is missing
```

**Linux**:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# Git: usually present, otherwise install it with your package manager
```

`uv` downloads a suitable Python by itself; you do not need to install Python.

### 3. Store the API key

```
uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp --store-key
```

Paste the API key secret at the prompt (input is hidden) and press Enter. It is stored in:

| OS | Default key file |
|---|---|
| Windows | `C:\Users\<you>\.config\ultimo\apikey` |
| macOS | `/Users/<you>/.config/ultimo/apikey` |
| Linux | `/home/<you>/.config/ultimo/apikey` |

On macOS/Linux the file gets mode `600`; on Windows it inherits the owner-only rights of your
user profile folder. The key never goes into the MCP config.

Paste in Windows terminals: right-click or `Ctrl+V` (Windows Terminal) / `Ctrl+Shift+V`.

Several Ultimo environments? Store each key in its own file with
`--store-key --key-file ~/.config/ultimo/<name>.apikey` and point `ULTIMO_API_KEY_FILE` at it.

### 4. Test the connection

**Windows** (PowerShell):

```powershell
$env:ULTIMO_BASE_URL = "https://yourcompany.ultimo.net"
uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp --self-test
```

**macOS / Linux**:

```bash
ULTIMO_BASE_URL=https://yourcompany.ultimo.net \
  uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp --self-test
```

Expected: `reachable: True`.

### 5a. Add to Claude Code

One line, works in PowerShell, bash and zsh. Read-only:

```
claude mcp add ultimo --scope user -e ULTIMO_BASE_URL=https://yourcompany.ultimo.net -- uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp
```

With writing enabled and job defaults:

```
claude mcp add ultimo --scope user -e ULTIMO_BASE_URL=https://yourcompany.ultimo.net -e ULTIMO_ALLOW_WRITE=1 -e ULTIMO_JOB_DEFAULTS=Context=128,Status=1 -- uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp
```

Check with `claude mcp list`, or `/mcp` inside Claude Code.

### 5b. Add to Codex

CLI (one line, any shell):

```
codex mcp add ultimo --env ULTIMO_BASE_URL=https://yourcompany.ultimo.net -- uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp
```

Or edit the config file: `~/.codex/config.toml` (Windows: `C:\Users\<you>\.codex\config.toml`):

```toml
[mcp_servers.ultimo]
command = "uvx"
args = ["--from", "git+https://github.com/ThomasInfield/ultimo-mcp", "ultimo-mcp"]

[mcp_servers.ultimo.env]
ULTIMO_BASE_URL = "https://yourcompany.ultimo.net"
# ULTIMO_ALLOW_WRITE = "1"
# ULTIMO_JOB_DEFAULTS = "Context=128,Status=1"
# ULTIMO_API_KEY_FILE = "~/.config/ultimo/other.apikey"
```

Check with `codex mcp list`, or `/mcp` inside Codex.

### Multiple Ultimo environments

Register the server once per environment under different names
(`ultimo-customer1`, `ultimo-customer2`), each with its own `ULTIMO_BASE_URL` and
`ULTIMO_API_KEY_FILE`.

## Configuration

| Variable | Required | Description |
|---|---|---|
| `ULTIMO_BASE_URL` | yes | `https://<customer>.ultimo.net` |
| `ULTIMO_API_KEY_FILE` | no | Key file; default `~/.config/ultimo/apikey`. `~`, `$VAR` and (Windows) `%VAR%` are expanded |
| `ULTIMO_API_KEY` | no | The key itself, instead of a file (not recommended) |
| `ULTIMO_ALLOW_WRITE` | no | `1` enables `ultimo_create_job` / `ultimo_update_job` (default off) |
| `ULTIMO_JOB_DEFAULTS` | no | Values merged into every new job: `Context=128,Status=1,Site=MAIN` or JSON `{"Context":128,"Status":1}`. In the `Key=Value` form plain integers become numbers and codes with a leading zero (`03`) stay text |
| `ULTIMO_COMPANY` | no | Sent as `Ultimo-Company` header, only for keys with multiple companies |
| `ULTIMO_LANGUAGE` | no | Sent as `Accept-Language`, e.g. `NL` or `en-US` |

Prefer the `Key=Value` form for `ULTIMO_JOB_DEFAULTS` on the command line: Windows
PowerShell 5.1 strips double quotes from arguments, which breaks JSON.

The key file may be plain text with or without a trailing newline, UTF-8 (with or without
BOM) or UTF-16, so a file saved with Notepad or PowerShell works too.

## Finding the right codes

Ultimo requires `Context` and `Status` when creating a job. These codes, and the codes for
priority, work order type etc., differ per Ultimo environment. Find them by reading
existing data:

- `ultimo_list_jobs` with `select="Id,Context,Status"` shows which `Context` and `Status`
  values existing jobs use.
- `ultimo_list_objects` on `WorkOrderType`, `Priority`, `SkillCategory` gives the lookup codes.

Observed in one environment (verify in yours): `Status` 1 = new/reported,
4 = active, 16 = finished (has `StatusFinishedDate`).

## Filter syntax

Ultimo uses an OData-like syntax (spaces are fine, the client encodes them):

```
Status eq 1
Description like '%printer%'
SkillCategory eq 'IT' and Priority eq '01'
StatusCreatedReportDate ge 2026-11-01
```

Operators: `eq ne gt ge lt le like in and or not`. See
[developer.ultimo.net](https://developer.ultimo.net/api-guide/rest/query-options).

## Security

- The API key is read from a file at start-up and only sent to `ULTIMO_BASE_URL` (HTTPS only).
- Writing is off unless `ULTIMO_ALLOW_WRITE=1`. Created and updated jobs are real records.
- `Id` and `SystemCompany` can never be set via the tools; entity names and Ids are validated.
- What the key can see and change is decided by its resources in Ultimo: give it the
  smallest set you need.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `uvx` / `git` not recognized (Windows) | Reopen the terminal after `winget install`; check with `uvx --version`, `git --version` |
| `API key file not found` | Run step 3, or set `ULTIMO_API_KEY_FILE` |
| `API key file contains whitespace` | The clipboard held something else; run `--store-key` again |
| `HTTP 401 ... InvalidApiKey` | Wrong or expired key, or the key is limited to other IP ranges |
| `Write tools are disabled` | Add `ULTIMO_ALLOW_WRITE=1` to the server env |
| Server not visible in `/mcp` | Restart Claude Code / Codex after adding it |

## Updating

`uvx` caches the package. To pick up a new version:

```
uvx --refresh --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp --version
```

Pin a version by adding a tag or commit: `git+https://github.com/ThomasInfield/ultimo-mcp@v0.2.0`.

## Development

```
git clone https://github.com/ThomasInfield/ultimo-mcp
cd ultimo-mcp
uv sync
uv run pytest
```

CI runs the tests on Windows, macOS and Linux (Python 3.11 and 3.13).

API docs: [developer.ultimo.net](https://developer.ultimo.net/). Each key also has its own
Swagger page under `https://<customer>.ultimo.net/docs/`.
