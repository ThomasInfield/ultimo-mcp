"""Thin async client for the Ultimo REST API (/api/v1/object/...)."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError

ENTITY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
MAX_ITEMS = 1000


class UltimoError(ToolError):
    """Error whose message is returned to the MCP client."""


def default_key_file() -> Path:
    """~/.config/ultimo/apikey on every OS (on Windows: %USERPROFILE%/.config/ultimo/apikey)."""
    return Path.home() / ".config" / "ultimo" / "apikey"


def resolve_path(raw: str) -> Path:
    """Expand ~, $VAR / ${VAR} and %VAR% (Windows), since MCP clients do not use a shell."""
    return Path(os.path.expanduser(os.path.expandvars(raw.strip().strip('"'))))


def read_key_file(path: Path) -> str:
    """Read a key file written by any editor/shell: handles UTF-8 BOM and UTF-16
    (Windows PowerShell 5.1 `>` / Out-File) and trailing newlines."""
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        text = data.decode("utf-8-sig")
    key = text.strip()
    if not key:
        raise UltimoError(f"API key file is empty: {path}")
    if any(ch.isspace() for ch in key):
        raise UltimoError(f"API key file contains whitespace, wrong content? {path}")
    return key


def write_key_file(path: Path, key: str) -> None:
    """Write the key as plain UTF-8 without newline; owner-only (0600) on macOS/Linux.
    On Windows the file inherits the ACL of the user profile folder (owner only)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write(key.strip())
    if os.name == "posix":
        path.chmod(0o600)


INT_RE = re.compile(r"^(0|-?[1-9][0-9]*)$")


def parse_defaults(raw: str) -> dict[str, Any]:
    """ULTIMO_JOB_DEFAULTS as JSON ({"Context":128}) or as Key=Value pairs separated by
    commas (Context=128,Status=1,Priority=03). The pair form avoids quoting problems in
    Windows shells. In pairs, plain integers become numbers; codes with a leading zero
    (03, 0002) stay strings."""
    raw = raw.strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise UltimoError(f"ULTIMO_JOB_DEFAULTS is not valid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise UltimoError("ULTIMO_JOB_DEFAULTS must be a JSON object")
        return value
    result: dict[str, Any] = {}
    for part in raw.split(","):
        key, sep, val = part.partition("=")
        key, val = key.strip(), val.strip()
        if not sep or not ENTITY_RE.match(key):
            raise UltimoError(f"ULTIMO_JOB_DEFAULTS: invalid pair {part.strip()!r}, expected Key=Value")
        result[key] = int(val) if INT_RE.match(val) else val
    return result


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Config:
    base_url: str
    api_key: str
    allow_write: bool = False
    company: str | None = None
    language: str | None = None
    job_defaults: dict[str, Any] = field(default_factory=dict)
    timeout: float = 30.0

    @classmethod
    def from_env(cls) -> "Config":
        base_url = os.environ.get("ULTIMO_BASE_URL", "").strip().rstrip("/")
        if not base_url.startswith("https://"):
            raise UltimoError("ULTIMO_BASE_URL must be set to https://<customer>.ultimo.net")

        key = os.environ.get("ULTIMO_API_KEY", "").strip()
        if not key:
            raw_path = os.environ.get("ULTIMO_API_KEY_FILE", "").strip()
            path = resolve_path(raw_path) if raw_path else default_key_file()
            if not path.is_file():
                raise UltimoError(
                    f"API key file not found: {path}. Run `ultimo-mcp --store-key` "
                    "or set ULTIMO_API_KEY_FILE / ULTIMO_API_KEY"
                )
            key = read_key_file(path)

        job_defaults = parse_defaults(os.environ.get("ULTIMO_JOB_DEFAULTS", ""))

        return cls(
            base_url=base_url,
            api_key=key,
            allow_write=_truthy(os.environ.get("ULTIMO_ALLOW_WRITE")),
            company=os.environ.get("ULTIMO_COMPANY") or None,
            language=os.environ.get("ULTIMO_LANGUAGE") or None,
            job_defaults=job_defaults,
        )


def check_entity(entity: str) -> str:
    if not ENTITY_RE.match(entity):
        raise UltimoError(f"Invalid entity name: {entity!r}")
    return entity


def key_segment(entity: str, object_id: str) -> str:
    """Build `Entity('id')` with OData quote escaping."""
    check_entity(entity)
    if not object_id or len(object_id) > 128:
        raise UltimoError("Invalid id")
    return f"{entity}('{object_id.replace(chr(39), chr(39) * 2)}')"


class UltimoClient:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        headers = {"ApiKey": cfg.api_key, "Accept": "application/json"}
        if cfg.company:
            headers["Ultimo-Company"] = cfg.company
        if cfg.language:
            headers["Accept-Language"] = cfg.language
        self._http = httpx.AsyncClient(
            base_url=f"{cfg.base_url}/api/v1/", headers=headers, timeout=cfg.timeout
        )

    async def _request(self, method: str, path: str, params: dict | None = None, body: Any = None) -> Any:
        try:
            r = await self._http.request(method, path, params=params, json=body)
        except httpx.HTTPError as exc:
            raise UltimoError(f"{method} {path}: {type(exc).__name__}: {exc}") from exc
        if r.status_code >= 400:
            try:
                detail = r.json()
            except ValueError:
                detail = r.text[:500]
            raise UltimoError(f"HTTP {r.status_code} on {method} {path}: {detail}")
        if not r.content:
            return None
        return r.json()

    async def list(
        self,
        entity: str,
        *,
        filter: str | None = None,
        select: str | None = None,
        orderby: str | None = None,
        expand: str | None = None,
        top: int = 25,
        skip: int = 0,
        follow_pages: bool = False,
    ) -> dict:
        check_entity(entity)
        top = max(1, min(int(top), MAX_ITEMS))
        params: dict[str, Any] = {"top": top}
        if skip:
            params["skip"] = int(skip)
        for name, value in (("filter", filter), ("select", select), ("orderby", orderby), ("expand", expand)):
            if value:
                params[name] = value

        data = await self._request("GET", f"object/{entity}", params=params)
        items = list(data.get("items", []))
        next_link = data.get("nextPageLink")
        while follow_pages and next_link and len(items) < top:
            if not next_link.startswith(self.cfg.base_url + "/"):
                raise UltimoError("nextPageLink points outside the configured Ultimo host")
            data = await self._request("GET", next_link)
            items.extend(data.get("items", []))
            next_link = data.get("nextPageLink")
        return {"count": len(items[:top]), "items": items[:top], "has_more": bool(next_link)}

    async def get(self, entity: str, object_id: str, expand: str | None = None) -> dict:
        params = {"expand": expand} if expand else None
        return await self._request("GET", f"object/{key_segment(entity, object_id)}", params=params)

    async def create(self, entity: str, body: dict) -> dict:
        return await self._request("POST", f"object/{check_entity(entity)}", body=body)

    async def patch(self, entity: str, object_id: str, body: dict) -> Any:
        return await self._request("PATCH", f"object/{key_segment(entity, object_id)}", body=body)
