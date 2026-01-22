import pytest
from pydantic import BaseModel

from toolbox import Toolbox, Tool


class SaveFileArgs(BaseModel):
    path: str
    content: str


def save_file(args: SaveFileArgs) -> str:
    """Save a file in the fake filesystem."""
    return f"{args.path}:{len(args.content)}"


async def write_config(version: int, environment: str) -> str:
    return f"{environment}@{version}"


@pytest.mark.asyncio
async def test_list_leaf_paths() -> None:
    toolbox = Toolbox({"files": save_file, "config": {"write": write_config}})

    listings = toolbox.list(paths=["files", "config/write"])
    tools = [tool for listing in listings for tool in listing.tools]
    names = {tool.name for tool in tools if isinstance(tool, Tool)}
    assert names == {"save_file", "write_config"}

    assert (
        await toolbox.exec("files", {"path": "/tmp/a", "content": "hi"}) == "/tmp/a:2"
    )
    assert (
        await toolbox.exec("config/write", {"version": 1, "environment": "dev"})
        == "dev@1"
    )


@pytest.mark.asyncio
async def test_list_directory_paths() -> None:
    toolbox = Toolbox({"group": {"nested": {"files": save_file}}})

    root_entries = toolbox.list()
    root_content = root_entries[0]
    root_paths = root_content.paths
    assert [path.path for path in root_paths] == ["group"]

    group_entries = toolbox.list(paths=["group"])
    group_content = group_entries[0]
    group_paths = group_content.paths
    assert [path.path for path in group_paths] == ["group/nested"]


@pytest.mark.asyncio
async def test_list_root_path_display() -> None:
    toolbox = Toolbox({"files": save_file})

    root_content = toolbox.list()[0]
    assert root_content.source_path == ""
    assert str(root_content).startswith("# Path: /")
