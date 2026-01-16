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


@pytest.mark.asyncio
async def test_list_leaf_paths() -> None:
    toolbox = Toolbox({"files": save_file, "config": {"write": write_config}})

    tools = toolbox.list(paths=["files", "config/write"])
    names = {tool.name for tool in tools}
    assert names == {"save_file", "write_config"}

    assert await toolbox.exec("files", {"path": "/tmp/a", "content": "hi"}) == "/tmp/a:2"
    assert await toolbox.exec("config/write", {"version": 1, "environment": "dev"}) == "dev@1"
