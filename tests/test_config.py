import os
import sys

import pytest

from ultimo_mcp import server
from ultimo_mcp.client import Config, UltimoError, key_segment, read_key_file, resolve_path, write_key_file

KEY = "ABCDEF0123456789ABCDEF0123456789"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    for var in [v for v in os.environ if v.startswith("ULTIMO_")]:
        monkeypatch.delenv(var)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("ULTIMO_BASE_URL", "https://example.ultimo.net/")


@pytest.mark.parametrize(
    "raw",
    [
        KEY.encode(),
        (KEY + "\n").encode(),
        (KEY + "\r\n").encode(),
        b"\xef\xbb\xbf" + KEY.encode(),  # UTF-8 BOM (PowerShell Set-Content -Encoding UTF8)
        (KEY + "\r\n").encode("utf-16"),  # UTF-16 LE BOM (Windows PowerShell 5.1 `>`)
    ],
)
def test_read_key_file_encodings(tmp_path, raw):
    p = tmp_path / "apikey"
    p.write_bytes(raw)
    assert read_key_file(p) == KEY


def test_read_key_file_rejects_pasted_command(tmp_path):
    p = tmp_path / "apikey"
    p.write_text("mkdir -p ~/.config/ultimo && wl-paste -n > apikey")
    with pytest.raises(UltimoError, match="whitespace"):
        read_key_file(p)


def test_write_key_file_roundtrip_and_permissions(tmp_path):
    p = tmp_path / "sub" / "apikey"
    write_key_file(p, KEY + "\n")
    assert p.read_bytes() == KEY.encode()
    if os.name == "posix":
        assert (p.stat().st_mode & 0o777) == 0o600


def test_default_key_file_used(tmp_path):
    write_key_file(tmp_path / ".config" / "ultimo" / "apikey", KEY)
    cfg = Config.from_env()
    assert cfg.api_key == KEY
    assert cfg.base_url == "https://example.ultimo.net"
    assert cfg.allow_write is False


def test_key_file_env_var_expansion(monkeypatch, tmp_path):
    write_key_file(tmp_path / "keys" / "k", KEY)
    monkeypatch.setenv("ULTIMO_KEYDIR", str(tmp_path / "keys"))
    style = "%ULTIMO_KEYDIR%/k" if sys.platform == "win32" else "$ULTIMO_KEYDIR/k"
    monkeypatch.setenv("ULTIMO_API_KEY_FILE", style)
    assert Config.from_env().api_key == KEY
    assert resolve_path("~/x") == tmp_path / "x"


def test_missing_key_message():
    with pytest.raises(UltimoError, match="--store-key"):
        Config.from_env()


def test_job_defaults_and_write_flag(monkeypatch):
    monkeypatch.setenv("ULTIMO_API_KEY", KEY)
    monkeypatch.setenv("ULTIMO_ALLOW_WRITE", "1")
    monkeypatch.setenv("ULTIMO_JOB_DEFAULTS", '{"Context": 128, "Status": 1}')
    cfg = Config.from_env()
    assert cfg.allow_write and cfg.job_defaults == {"Context": 128, "Status": 1}


def test_http_base_url_rejected(monkeypatch):
    monkeypatch.setenv("ULTIMO_BASE_URL", "http://example.ultimo.net")
    with pytest.raises(UltimoError):
        Config.from_env()


def test_key_segment_escaping():
    assert key_segment("Job", "00012") == "Job('00012')"
    assert key_segment("Job", "a'b") == "Job('a''b')"
    with pytest.raises(UltimoError):
        key_segment("Job/../x", "1")


def test_store_key(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "  " + KEY + "  ")
    target = tmp_path / "stored"
    assert server.store_key(str(target)) == 0
    assert read_key_file(target) == KEY
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "not a key")
    assert server.store_key(str(target)) == 1
    assert read_key_file(target) == KEY


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", {}),
        ('{"Context":128,"Status":1}', {"Context": 128, "Status": 1}),
        ("Context=128,Status=1", {"Context": 128, "Status": 1}),
        ("Context=128, Priority=03, Site=MAIN, WorkOrderType=0002",
         {"Context": 128, "Priority": "03", "Site": "MAIN", "WorkOrderType": "0002"}),
    ],
)
def test_parse_defaults(raw, expected):
    from ultimo_mcp.client import parse_defaults

    assert parse_defaults(raw) == expected


@pytest.mark.parametrize("raw", ["{Context:128}", "Context", "Con text=1", "[1]"])
def test_parse_defaults_invalid(raw):
    from ultimo_mcp.client import parse_defaults

    with pytest.raises(UltimoError):
        parse_defaults(raw)
