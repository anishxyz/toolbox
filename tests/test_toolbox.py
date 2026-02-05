import pytest
from pydantic import BaseModel

from toolbox import Toolbox


class SaveFileArgs(BaseModel):
    path: str
    content: str


def save_file(args: SaveFileArgs) -> str:
    """Save a file in the fake filesystem."""
    return f"{args.path}:{len(args.content)}"


async def write_config(version: int, environment: str) -> str:
    return f"{environment}@{version}"


def tag_release(build: int, metadata: SaveFileArgs) -> str:
    return f"{build}+{metadata.path}"


class ToolClassUser:
    async def restart_service(self, service: str) -> str:
        return service.upper()


@pytest.mark.asyncio
async def test_list_and_exec() -> None:
    user = ToolClassUser()
    toolbox = Toolbox(
        tools={
            "files": save_file,
            "config": {"write": write_config},
            "releases": tag_release,
            "services": user.restart_service,
        }
    )

    entries = toolbox.list()
    content = entries[0]
    tools = content.tools
    paths = content.paths
    names = {tool.name for tool in tools}
    assert names == {"save_file", "tag_release", "restart_service"}
    assert [path.path for path in paths] == ["config"]

    save_tool = next(tool for tool in tools if tool.name == "save_file")
    assert save_tool.description == "Save a file in the fake filesystem."

    save_schema = next(tool for tool in tools if tool.name == "save_file").args
    assert "properties" in save_schema
    assert set(save_schema["properties"].keys()) == {"path", "content"}

    release_schema = next(tool for tool in tools if tool.name == "tag_release").args
    assert set(release_schema["properties"].keys()) == {"build", "metadata"}
    assert "properties" in release_schema["properties"]["metadata"]

    restart_schema = next(tool for tool in tools if tool.name == "restart_service").args
    assert "self" not in restart_schema["properties"]
    assert set(restart_schema["properties"].keys()) == {"service"}

    assert (
        await toolbox.exec("files", {"path": "/tmp/file.txt", "content": "hi"})
        == "/tmp/file.txt:2"
    )
    assert (
        await toolbox.exec("config/write", {"version": 5, "environment": "prod"})
        == "prod@5"
    )
    assert (
        await toolbox.exec(
            "releases", {"build": 7, "metadata": {"path": "/tmp/rel", "content": "ok"}}
        )
        == "7+/tmp/rel"
    )
    assert await toolbox.exec("services", {"service": "api"}) == "API"


def alpha(value: str) -> str:
    return value


def beta(value: str) -> str:
    return value


def gamma(value: str) -> str:
    return value


def delta(value: str) -> str:
    return value


def test_add_toolboxes() -> None:
    left = Toolbox({"alpha": alpha, "group": {"gamma": gamma}})
    right = Toolbox({"beta": beta, "group": {"delta": delta}})

    merged = left + right

    root = merged.list()[0]
    root_names = {tool.name for tool in root.tools}
    assert root_names == {"alpha", "beta"}
    assert [path.path for path in root.paths] == ["group"]

    group = merged.list(paths=["group"])[0]
    group_names = {tool.name for tool in group.tools}
    assert group_names == {"gamma", "delta"}


def test_add_toolboxes_conflict() -> None:
    left = Toolbox({"alpha": alpha})
    right = Toolbox({"alpha": beta})

    with pytest.raises(ValueError, match="Conflict at path 'alpha'"):
        _ = left + right


def test_to_prompt() -> None:
    toolbox = Toolbox({})
    prompt = toolbox.to_prompt()
    assert "list_toolbox_tools" in prompt
    assert "exec_toolbox_tool" in prompt
    assert "paths" in prompt
    assert "path" in prompt
    assert "args" in prompt


def test_root_listing_path_format() -> None:
    toolbox = Toolbox({"gmail": {"send": alpha}})
    listing = toolbox.list(paths=["/"])[0]
    assert [path.path for path in listing.paths] == ["gmail"]


@pytest.mark.asyncio
async def test_mounting_toolboxes() -> None:
    service = ToolClassUser()
    child = Toolbox({"files": save_file})
    parent = (
        Toolbox({})
        .mount("tools", toolbox=child)
        .mount("tools/services", tool=service.restart_service)
    )

    root_entries = parent.list()
    root_content = root_entries[0]
    root_paths = root_content.paths
    assert [path.path for path in root_paths] == ["tools"]

    entries = parent.list(paths=["tools"])
    tools = entries[0].tools
    names = {tool.name for tool in tools}
    assert names == {"save_file", "restart_service"}

    assert (
        await parent.exec("tools/files", {"path": "/tmp/a", "content": "b"})
        == "/tmp/a:1"
    )
    assert await parent.exec("tools/services", {"service": "api"}) == "API"
