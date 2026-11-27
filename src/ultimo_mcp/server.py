"""Ultimo MCP server: read jobs/objects, create and update jobs (write is opt-in)."""

from __future__ import annotations

import asyncio
import logging
import sys
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from ultimo_mcp.client import (
    Config,
    UltimoClient,
    UltimoError,
    default_key_file,
    read_key_file,
    resolve_path,
    write_key_file,
)

mcp = MCPServer(
    "ultimo",
    instructions=(
        "Ultimo (EAM/servicedesk) REST API. Jobs are tickets/work orders. "
        "Use ultimo_list_objects on lookup entities (WorkOrderType, Priority, SkillCategory, "
        "Department, Employee, Site) to find valid codes before creating or updating a job. "
        "Write tools create real records: only use them on an explicit request from the user."
    ),
)

READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True)
UPDATE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=True)

# Properties the API rejects or that must never be sent from here.
PROTECTED_FIELDS = {"Id", "SystemCompany"}

_client: UltimoClient | None = None


def client() -> UltimoClient:
    global _client
    if _client is None:
        _client = UltimoClient(Config.from_env())
    return _client


def require_write() -> None:
    if not client().cfg.allow_write:
        raise UltimoError("Write tools are disabled. Set ULTIMO_ALLOW_WRITE=1 in the MCP server env to enable them.")


def clean_fields(fields: dict[str, Any] | None) -> dict[str, Any]:
    fields = dict(fields or {})
    blocked = PROTECTED_FIELDS & fields.keys()
    if blocked:
        raise UltimoError(f"Fields not allowed: {sorted(blocked)}")
    return fields


@mcp.tool(annotations=READ)
async def ultimo_info() -> dict:
    """Show the configured Ultimo instance, whether writes are enabled, the job defaults,
    and test connectivity with a single read."""
    c = client()
    try:
        await c.list("Job", top=1, select="Id")
        reachable: Any = True
    except UltimoError as exc:
        reachable = str(exc)
    return {
        "base_url": c.cfg.base_url,
        "write_enabled": c.cfg.allow_write,
        "job_defaults": c.cfg.job_defaults,
        "reachable": reachable,
    }


@mcp.tool(annotations=READ)
async def ultimo_list_jobs(
    filter: str | None = None,
    top: int = 25,
    skip: int = 0,
    orderby: str = "Id desc",
    select: str | None = "Id,Description,Status,Priority,WorkOrderType,SkillCategory,Employee,Department,StatusCreatedReportDate",
    follow_pages: bool = True,
) -> dict:
    """List jobs (tickets). `filter` uses Ultimo/OData syntax, e.g.
    "Status eq 1", "Description like '%printer%'", "SkillCategory eq 'IT' and Priority eq '01'",
    "StatusCreatedReportDate ge 2026-11-01". Operators: eq ne gt ge lt le like in and or not.
    Pass select=None to return all properties."""
    return await client().list(
        "Job", filter=filter, select=select, orderby=orderby, top=top, skip=skip, follow_pages=follow_pages
    )


@mcp.tool(annotations=READ)
async def ultimo_get_job(job_id: str, expand: str | None = None) -> dict:
    """Get one job by Id (e.g. '00173910') with all properties. `expand` optionally
    includes related objects, e.g. 'Employee,Department'."""
    return await client().get("Job", job_id, expand=expand)


@mcp.tool(annotations=READ)
async def ultimo_list_objects(
    entity: str,
    filter: str | None = None,
    top: int = 50,
    skip: int = 0,
    orderby: str | None = None,
    select: str | None = None,
    follow_pages: bool = True,
) -> dict:
    """List objects of any Ultimo entity the API key may read, e.g. lookup tables
    WorkOrderType, Priority, SkillCategory, Department, Employee, Site, Equipment.
    Same filter syntax as ultimo_list_jobs."""
    return await client().list(
        entity, filter=filter, select=select, orderby=orderby, top=top, skip=skip, follow_pages=follow_pages
    )


@mcp.tool(annotations=READ)
async def ultimo_get_object(entity: str, object_id: str, expand: str | None = None) -> dict:
    """Get one object of any entity by Id, e.g. entity='Employee', object_id='001553'."""
    return await client().get(entity, object_id, expand=expand)


@mcp.tool(annotations=WRITE)
async def ultimo_create_job(
    description: str,
    report_text: str | None = None,
    status: int | None = None,
    priority: str | None = None,
    work_order_type: str | None = None,
    skill_category: str | None = None,
    department: str | None = None,
    employee: str | None = None,
    site: str | None = None,
    equipment: str | None = None,
    external_id: str | None = None,
    extra_fields: dict[str, Any] | None = None,
) -> dict:
    """Create a job (ticket) in Ultimo. Creates a REAL record: only on explicit user request.
    `description` is the short title, `report_text` the longer report. Codes (priority,
    work_order_type, skill_category, department, employee, site) are Ultimo Ids; look them up
    with ultimo_list_objects. Values not given fall back to ULTIMO_JOB_DEFAULTS
    (typically Context and Status). `external_id` can hold a reference from another system.
    Returns the created job including its new Id."""
    require_write()
    c = client()
    body: dict[str, Any] = dict(c.cfg.job_defaults)
    body.update(clean_fields(extra_fields))
    explicit = {
        "Description": description,
        "ReportText": report_text,
        "Status": status,
        "Priority": priority,
        "WorkOrderType": work_order_type,
        "SkillCategory": skill_category,
        "Department": department,
        "Employee": employee,
        "Site": site,
        "Equipment": equipment,
        "ExternalId": external_id,
    }
    body.update({k: v for k, v in explicit.items() if v is not None})
    missing = [k for k in ("Context", "Status") if k not in body]
    if missing:
        raise UltimoError(f"Missing required {missing}: pass them or set ULTIMO_JOB_DEFAULTS")
    return await c.create("Job", body)


@mcp.tool(annotations=UPDATE)
async def ultimo_update_job(job_id: str, fields: dict[str, Any]) -> dict:
    """Update properties of an existing job with PATCH, e.g.
    {"Status": 16}, {"Priority": "01"}, {"FeedbackText": "..."}. Changes a REAL record:
    only on explicit user request. Returns the job as read back after the update."""
    require_write()
    body = clean_fields(fields)
    if not body:
        raise UltimoError("No fields to update")
    c = client()
    await c.patch("Job", job_id, body)
    return await c.get("Job", job_id)


def self_test() -> int:
    async def run() -> dict:
        return await ultimo_info()

    try:
        info = asyncio.run(run())
    except UltimoError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 1
    for k, v in info.items():
        print(f"{k}: {v}")
    return 0 if info["reachable"] is True else 1


def store_key(key_file: str | None) -> int:
    """Ask for the API key secret (hidden input) and store it in the key file."""
    import getpass

    path = resolve_path(key_file) if key_file else default_key_file()
    key = getpass.getpass(f"Ultimo API key secret (input hidden, stored in {path}): ").strip()
    if not key:
        print("No key entered, nothing stored.", file=sys.stderr)
        return 1
    if any(ch.isspace() for ch in key):
        print("Key contains whitespace, nothing stored. Check what you pasted.", file=sys.stderr)
        return 1
    write_key_file(path, key)
    read_key_file(path)
    print(f"Stored {len(key)} characters in {path}")
    return 0


def main() -> None:
    import argparse
    from importlib.metadata import version

    ap = argparse.ArgumentParser(prog="ultimo-mcp", description="MCP server for the Ultimo REST API (stdio).")
    ap.add_argument("--self-test", action="store_true", help="check config and connectivity, then exit")
    ap.add_argument("--store-key", action="store_true", help="prompt for the API key and store it in the key file")
    ap.add_argument("--key-file", help=f"key file for --store-key (default {default_key_file()})")
    ap.add_argument("--version", action="version", version=f"%(prog)s {version('ultimo-mcp')}")
    args = ap.parse_args()

    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args.store_key:
        sys.exit(store_key(args.key_file))
    if args.self_test:
        sys.exit(self_test())
    mcp.run()


if __name__ == "__main__":
    main()
