# toolbox

- utility to expose tools to LLM models via virtual filesystem
- avoid bloating context by giving models the ability to search tools


## Install

```bash
uv add "toolbox @ git+https://github.com/anishxyz/toolbox"
```

## example usage
```python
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


class Service:
    async def restart(self, service: str) -> str:
        return service.upper()


toolbox = Toolbox(
    tools={
        "files": save_file,
        "config": {"write": write_config},
        "services": Service().restart,
        "deploy": {
            "staging": {"restart": Service().restart},
        },
    }
)

# list top-level paths + tools
root_listing = toolbox.list()
print(root_listing[0])

# list specific path entries
config_listing = toolbox.list(paths=["config"])[0]
print(config_listing)

result = await toolbox.exec("files", {"path": "/tmp/file.txt", "content": "hi"})
print(result)
```

## openai agents example
Install the extra:

```bash
uv add "toolbox[agents] @ git+https://github.com/anishxyz/toolbox"
```

Then expose the toolbox as tools:

```python
from agents import Agent, Runner

from toolbox import Toolbox


toolbox = Toolbox(
    tools={
        "files": save_file,
        "config": {"write": write_config},
    }
)

agent = Agent(
    name="Toolbox agent",
    instructions="Use the toolbox tools to list or execute actions.",
    tools=toolbox.as_tools(),
)

result = await Runner.run(agent, input="List available tools.")
print(result.final_output)
```
