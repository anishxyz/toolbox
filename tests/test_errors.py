import pytest
from pydantic import BaseModel

from toolbox import Toolbox, Tool


class SaveFileArgs(BaseModel):
    path: str
    content: str


def save_file(args: SaveFileArgs) -> str:
    return f"{args.path}:{len(args.content)}"


async def write_config(version: int, environment: str) -> str:
    return f"{environment}@{version}"


@pytest.mark.asyncio
async def test_mount_and_path_errors() -> None:
    toolbox = Toolbox({"files": save_file, "config": {"write": write_config}})

    with pytest.raises(
        ValueError, match="Provide exactly one of tool, tools, or toolbox"
    ):
        toolbox.mount("tools")

    with pytest.raises(ValueError, match="already exists"):
        toolbox.mount("files", tool=save_file)

    with pytest.raises(ValueError, match="Unknown path"):
        await toolbox.exec("missing", {})

    with pytest.raises(ValueError, match="not a callable"):
        await toolbox.exec("config", {})

    with pytest.raises(ValueError, match="Unknown path"):
        toolbox.list(paths=["missing"])

    entries = toolbox.list(paths=["config"])
    content = entries[0]
    tools = content.tools
    paths = content.paths
    assert {tool.name for tool in tools if isinstance(tool, Tool)} == {"write_config"}
    assert paths == []
