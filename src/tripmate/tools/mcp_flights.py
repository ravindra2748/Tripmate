import os
from pathlib import Path
from typing import Any

from langchain_core.tools import StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient

from tripmate.config import settings
from tripmate.logger import get_logger, log_event

logger = get_logger("tripmate.tools.mcp_flights", settings.log_level)

MAX_MCP_OUTPUT_CHARS = 4500


def _truncate_mcp_output(raw: Any, max_chars: int = MAX_MCP_OUTPUT_CHARS) -> str:
    """Convert MCP tool output to plain text and cap size to stay under LLM TPM limits."""
    if isinstance(raw, list):
        parts = [
            block.get("text", str(block)) if isinstance(block, dict) else str(block)
            for block in raw
        ]
        text = "\n".join(parts)
    else:
        text = str(raw)

    if len(text) <= max_chars:
        return text

    # Cut at the last newline so we don't slice mid-offer
    cut = text.rfind("\n", 0, max_chars)
    trimmed = text[: cut if cut > max_chars // 2 else max_chars]
    return (
        f"{trimmed}\n\n"
        f"[Truncated from {len(text)} to {len(trimmed)} chars to fit LLM token limits. "
        f"Showing top flight offers only.]"
    )


def _wrap_with_truncation(tool: Any, max_chars: int = MAX_MCP_OUTPUT_CHARS) -> StructuredTool:
    original_coro = getattr(tool, "coroutine", None)
    is_content_and_artifact = getattr(tool, "response_format", None) == "content_and_artifact"

    async def _wrapped(**kwargs: Any) -> str:
        if original_coro is not None:
            result = await original_coro(**kwargs)
            if is_content_and_artifact and isinstance(result, tuple) and len(result) == 2:
                result = result[0]
        else:
            result = await tool.ainvoke(kwargs)
        return _truncate_mcp_output(result, max_chars=max_chars)

    return StructuredTool(
        name=tool.name,
        description=tool.description,
        args_schema=tool.args_schema,
        coroutine=_wrapped,
        handle_tool_error=True,
    )


async def load_flight_mcp_tools() -> list[Any]:
    """Connect to the local flights-mcp server over stdio and return LangGraph tools."""
    if not settings.enable_flights_mcp:
        return []

    mcp_dir = Path(settings.flights_mcp_dir)
    if not settings.flights_mcp_dir or not mcp_dir.exists():
        log_event(
            logger,
            "mcp_disabled_missing_dir",
            level="WARNING",
            flights_mcp_dir=settings.flights_mcp_dir,
        )
        return []

    if not settings.duffel_api_key_live:
        log_event(logger, "mcp_disabled_missing_key", level="WARNING")
        return []

    # Remove TripMate's VIRTUAL_ENV so flights-mcp uses its own environment cleanly
    subprocess_env = {k: v for k, v in os.environ.items() if k.upper() != "VIRTUAL_ENV"}
    subprocess_env["DUFFEL_API_KEY_LIVE"] = settings.duffel_api_key_live

    win_exe = mcp_dir / ".venv" / "Scripts" / "flights-mcp.exe"
    posix_exe = mcp_dir / ".venv" / "bin" / "flights-mcp"

    if win_exe.exists():
        server_config = {
            "transport": "stdio",
            "command": str(win_exe),
            "args": [],
            "env": subprocess_env,
        }
    elif posix_exe.exists():
        server_config = {
            "transport": "stdio",
            "command": str(posix_exe),
            "args": [],
            "env": subprocess_env,
        }
    else:
        server_config = {
            "transport": "stdio",
            "command": "uv",
            "args": ["--quiet", "--directory", str(mcp_dir), "run", "flights-mcp"],
            "env": subprocess_env,
        }

    client = MultiServerMCPClient({"flights-mcp": server_config})

    raw_tools = await client.get_tools()
    wrapped_tools = [_wrap_with_truncation(t) for t in raw_tools]

    log_event(
        logger,
        "mcp_tools_loaded",
        server="flights-mcp",
        tools=[t.name for t in wrapped_tools],
    )
    return wrapped_tools