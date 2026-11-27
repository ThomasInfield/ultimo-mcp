# ultimo-mcp

MCP server for the [Ultimo](https://www.ultimo.com) REST API. Lets Claude Code, Codex
or any other MCP client read and create Ultimo **jobs** (tickets / work orders) and read
lookup tables. Writing is off by default.

Runs straight from GitHub with [`uvx`](https://docs.astral.sh/uv/), no clone or install needed.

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

### 1. Get an API key in Ultimo

An Ultimo application manager creates the key in the Ultimo Configuration Tool
(*API keys*). Per key, check:

- **Resources**: `Job` (read, and insert/update if you want to write), plus the lookup
  entities you need (`WorkOrderType`, `Priority`, `SkillCategory`, `Department`, `Employee`, `Site`).
- **Expiration date**: keys expire, plan a renewal.
- Copy the **API key secret**.

Note: per the Ultimo docs, insert/update via the REST API is available for cloud (Azure) environments.

### 2. Store the key in a file (not in the MCP config)

Copy the API key secret to your clipboard, then:

```bash
mkdir -p ~/.config/ultimo
# Linux (Wayland):
wl-paste -n > ~/.config/ultimo/apikey
# macOS:
# pbpaste > ~/.config/ultimo/apikey
chmod 600 ~/.config/ultimo/apikey
```

Check it holds only the key (no spaces, no newline):

```bash
wc -c ~/.config/ultimo/apikey   # typically 32
```

Several Ultimo environments? Use one file per environment, e.g. `~/.config/ultimo/<name>.apikey`.

### 3. Install uv (once)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 4. Test from the command line

```bash
ULTIMO_BASE_URL=https://yourcompany.ultimo.net \
ULTIMO_API_KEY_FILE=~/.config/ultimo/apikey \
uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp --self-test
```

Expected: `reachable: True`.

### 5a. Add to Claude Code

Read-only:

```bash
claude mcp add ultimo --scope user \
  -e ULTIMO_BASE_URL=https://yourcompany.ultimo.net \
  -e ULTIMO_API_KEY_FILE=$HOME/.config/ultimo/apikey \
  -- uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp
```

With writing enabled and job defaults:

```bash
claude mcp add ultimo --scope user \
  -e ULTIMO_BASE_URL=https://yourcompany.ultimo.net \
  -e ULTIMO_API_KEY_FILE=$HOME/.config/ultimo/apikey \
  -e ULTIMO_ALLOW_WRITE=1 \
  -e 'ULTIMO_JOB_DEFAULTS={"Context":128,"Status":1}' \
  -- uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp
```

Check with `claude mcp list` or `/mcp` inside Claude Code.

### 5b. Add to Codex

In `~/.codex/config.toml`:

```toml
[mcp_servers.ultimo]
command = "uvx"
args = ["--from", "git+https://github.com/ThomasInfield/ultimo-mcp", "ultimo-mcp"]

[mcp_servers.ultimo.env]
ULTIMO_BASE_URL = "https://yourcompany.ultimo.net"
ULTIMO_API_KEY_FILE = "/home/<you>/.config/ultimo/apikey"
# ULTIMO_ALLOW_WRITE = "1"
# ULTIMO_JOB_DEFAULTS = '{"Context":128,"Status":1}'
```

Or via the CLI:

```bash
codex mcp add ultimo \
  --env ULTIMO_BASE_URL=https://yourcompany.ultimo.net \
  --env ULTIMO_API_KEY_FILE=$HOME/.config/ultimo/apikey \
  -- uvx --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp
```

Check with `codex mcp list` or `/mcp` inside Codex.

### Multiple Ultimo environments

Register the server once per environment under different names
(`ultimo-customer1`, `ultimo-customer2`), each with its own `ULTIMO_BASE_URL` and key file.

## Configuration

| Variable | Required | Description |
|---|---|---|
| `ULTIMO_BASE_URL` | yes | `https://<customer>.ultimo.net` |
| `ULTIMO_API_KEY_FILE` | yes* | Path to a file containing the API key secret (`~` allowed) |
| `ULTIMO_API_KEY` | yes* | The key itself; prefer the file variant |
| `ULTIMO_ALLOW_WRITE` | no | `1` enables `ultimo_create_job` / `ultimo_update_job` (default off) |
| `ULTIMO_JOB_DEFAULTS` | no | JSON object merged into every new job, e.g. `{"Context":128,"Status":1,"Site":"MAIN"}` |
| `ULTIMO_COMPANY` | no | Sent as `Ultimo-Company` header, only for keys with multiple companies |
| `ULTIMO_LANGUAGE` | no | Sent as `Accept-Language`, e.g. `NL` or `en-US` |

\* one of the two.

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

- The API key is read from a file at start-up and only sent to `ULTIMO_BASE_URL`.
- Writing is off unless `ULTIMO_ALLOW_WRITE=1`. Created and updated jobs are real records.
- `Id` and `SystemCompany` can never be set via the tools; entity names and Ids are validated.
- What the key can see and change is decided by its resources in Ultimo: give it the
  smallest set you need.

## Updating

`uvx` caches the package. To pick up a new version:

```bash
uvx --refresh --from git+https://github.com/ThomasInfield/ultimo-mcp ultimo-mcp --self-test
```

Pin a version by adding a tag or commit: `git+https://github.com/ThomasInfield/ultimo-mcp@v0.1.0`.

## Development

```bash
git clone https://github.com/ThomasInfield/ultimo-mcp && cd ultimo-mcp
uv sync
ULTIMO_BASE_URL=... ULTIMO_API_KEY_FILE=... uv run ultimo-mcp --self-test
```

API docs: [developer.ultimo.net](https://developer.ultimo.net/). Each key also has its own
Swagger page under `https://<customer>.ultimo.net/docs/`.
