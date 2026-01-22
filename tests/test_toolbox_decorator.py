import pytest

from toolbox import Toolbox, hammer


@hammer(name="save", description="Save content to storage.")
def save_content(path: str, content: str) -> str:
    return f"{path}:{content}"


class Service:
    @hammer(name="restart", description="Restart a service by name.")
    async def restart(self, service: str) -> str:
        return service.upper()


@pytest.mark.asyncio
async def test_tool_decorator_metadata() -> None:
    service = Service()
    toolbox = Toolbox({"files": save_content, "services": service.restart})

    tools = toolbox.list()[0].tools
    by_name = {tool.name: tool for tool in tools}

    assert by_name["save"].description == "Save content to storage."
    assert by_name["restart"].description == "Restart a service by name."

    assert await toolbox.exec("files", {"path": "/tmp/a", "content": "b"}) == "/tmp/a:b"
    assert await toolbox.exec("services", {"service": "api"}) == "API"
