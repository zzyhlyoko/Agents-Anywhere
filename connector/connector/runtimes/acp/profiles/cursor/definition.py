"""Cursor's installed agent CLI, launched through its hidden ``acp`` subcommand.

The installer ships ``cursor-agent``/``agent`` shims. On Windows they are
``.cmd``/``.ps1`` wrappers around ``versions/<build>/node.exe index.js``, which
the shared launcher refuses to run, so the launch is assembled here instead.
On every other platform the shim is a real executable and the shared launcher
handles it.
"""

from __future__ import annotations

import asyncio
import re
import subprocess
import sys
from pathlib import Path

from ...domain.agents import AcpAgentDefinition, Executable
from ...domain.definitions import AcpError, LaunchDefinition
from ...infrastructure.launch import CHECK_SECONDS, local_launch, resolve_executable
from .dialect import CursorDialect

#: Installer build folders look like ``2026.12.04-3564be9``.
BUILD_DIRECTORY = re.compile(r"^\d{4}\.\d{1,2}\.\d{1,2}(?:-\d{2}-\d{2}-\d{2})?-[0-9a-f]+$")


def dialect(_context) -> CursorDialect:
    return CursorDialect()


def prepare_launch(context):
    """Assemble the Windows launch; other platforms keep the shared one."""
    definition = context.definition
    values = dict(context.config.values)

    async def launch() -> LaunchDefinition:
        if sys.platform != "win32":
            return await asyncio.to_thread(local_launch, definition, values)
        shim = await asyncio.to_thread(resolve_executable, definition, values)
        node, entry = await asyncio.to_thread(build_entry, shim)
        version = await asyncio.to_thread(read_version, node, entry)
        return LaunchDefinition(
            str(node),
            (str(entry), *definition.arguments),
            f"{definition.runtime_type}-{version}",
        )

    return launch


def build_entry(shim: Path) -> tuple[Path, Path]:
    """The build's bundled Node and CLI entry point.

    The installer puts the shim next to ``versions/``. A configured ``cliPath``
    may instead point at a shim inside one build directory (the copy a GUI app
    keeps for itself), so both layouts are accepted.
    """
    bundled = (shim.parent / "node.exe", shim.parent / "index.js")
    if all(item.is_file() for item in bundled):
        return bundled
    versions = shim.parent / "versions"
    builds = (
        sorted(
            (
                item
                for item in versions.iterdir()
                if item.is_dir() and BUILD_DIRECTORY.match(item.name)
            ),
            key=lambda item: item.name,
            reverse=True,
        )
        if versions.is_dir()
        else []
    )
    for build in builds:
        node, entry = build / "node.exe", build / "index.js"
        if node.is_file() and entry.is_file():
            return node, entry
    raise AcpError(
        "cursor_cli_incomplete",
        "Cursor CLI 安装不完整，缺少运行文件。请重新安装 Cursor CLI 后重试。",
    )


def read_version(node: Path, entry: Path) -> str:
    try:
        result = subprocess.run(
            [str(node), str(entry), "--version"],
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CHECK_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return lines[-1] if lines else "unknown"


CURSOR = AcpAgentDefinition(
    runtime_type="cursor",
    display_name="Cursor",
    # ``acp`` is a hidden subcommand: it starts the Agent Client Protocol server.
    executable=Executable(
        "cursor-agent",
        candidates=(
            "~/.local/bin/cursor-agent",
            "%LOCALAPPDATA%/cursor-agent/cursor-agent.cmd",
        ),
    ),
    arguments=("acp",),
    version=("--version",),
    # ``session/new`` advertises ``sessionCapabilities.list`` and ``loadSession``.
    native_inventory=True,
    dialect=dialect,
    prepare_launch=prepare_launch,
    # ``agent login`` signs the device in and opens the browser itself; AA only
    # runs it after the user agrees to sign in.
    login_arguments=("login",),
)
