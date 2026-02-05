import inspect
import json

import pytest
from pydantic import BaseModel

from toolbox import Toolbox


class SaveFileArgs(BaseModel):
    path: str
    content: str


def save_file(args: SaveFileArgs) -> str:
    return f"{args.path}:{len(args.content)}"


async def write_config(version: int, environment: str) -> str:
    return f"{environment}@{version}"


def ping(target: str) -> str:
    return f"pong:{target}"


async def _run_tool(tool: object, **kwargs: object) -> object:
    if hasattr(tool, "on_invoke_tool"):
        from agents.tool_context import ToolContext

        raw_args = json.dumps(kwargs)
        ctx = ToolContext(
            context=None,
            tool_name=getattr(tool, "name", "tool"),
            tool_call_id="test-call",
            tool_arguments=raw_args,
        )
        result = tool.on_invoke_tool(ctx, raw_args)
        if inspect.isawaitable(result):
            return await result
        return result

    for attr in ("run", "__call__", "call"):
        if hasattr(tool, attr):
            func = getattr(tool, attr)
            result = func(**kwargs)
            if inspect.isawaitable(result):
                return await result
            return result
    if hasattr(tool, "function"):
        func = getattr(tool, "function")
        result = func(**kwargs)
        if inspect.isawaitable(result):
            return await result
        return result
    raise RuntimeError("Unsupported FunctionTool API")


@pytest.mark.asyncio
async def test_openai_toolbox_tools_output() -> None:
    pytest.importorskip("agents")

    toolbox = Toolbox(
        tools={
            "files": save_file,
            "config": {"write": write_config},
            "group": {"nested": {"ping": ping}},
        }
    )

    list_tool, exec_tool = toolbox.as_tools()

    print("LIST TOOL OUTPUT (root):")
    print(await _run_tool(list_tool, paths=None))
    print("LIST TOOL OUTPUT (config):")
    print(await _run_tool(list_tool, paths=["config"]))
    print("EXEC TOOL OUTPUT:")
    print(
        await _run_tool(
            exec_tool, path="files", args={"path": "/tmp/file.txt", "content": "hi"}
        )
    )


@pytest.mark.asyncio
async def test_openai_toolbox_list_summarizes_directory() -> None:
    pytest.importorskip("agents")

    toolbox = Toolbox(
        tools={
            "files": save_file,
            "config": {"write": write_config},
        }
    )

    list_tool, _exec_tool = toolbox.as_tools()

    root_listing = await _run_tool(list_tool, paths=None)
    assert "properties" not in root_listing

    dir_listing = await _run_tool(list_tool, paths=["config"])
    assert "properties" not in dir_listing

    tool_listing = await _run_tool(list_tool, paths=["files"])
    assert "properties" in tool_listing


@pytest.mark.asyncio
async def test_openai_function_tool_entries() -> None:
    pytest.importorskip("agents")
    from agents import function_tool

    @function_tool
    def greet(name: str) -> str:
        return f"hi {name}"

    toolbox = Toolbox({"greeting": greet})

    entries = toolbox.list()
    tools = entries[0].tools
    assert {tool.name for tool in tools} == {"greet"}

    result = await toolbox.exec("greeting", {"name": "world"})
    assert result == "hi world"


@pytest.mark.asyncio
async def test_mount_function_tools_list() -> None:
    pytest.importorskip("agents")
    from agents import function_tool

    @function_tool
    def greet(name: str) -> str:
        return f"hi {name}"

    def ping(target: str) -> str:
        return f"pong:{target}"

    toolbox = Toolbox({})
    toolbox.mount("composio", tools=[greet, ping])

    entries = toolbox.list(paths=["composio"])
    tools = entries[0].tools
    assert {tool.name for tool in tools} == {"greet", "ping"}

    assert await toolbox.exec("composio/greet", {"name": "world"}) == "hi world"
    assert await toolbox.exec("composio/ping", {"target": "earth"}) == "pong:earth"
