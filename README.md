# toolbox

[![CI](https://github.com/anishxyz/toolbox/actions/workflows/ci.yml/badge.svg)](https://github.com/anishxyz/toolbox/actions/workflows/ci.yml)

Minimal "fake filesystem" for Python callables. You register tools under
paths, list them with JSON schemas, and execute them by path.

## Features

- Tools can be functions or instance methods (self/cls is ignored).
- Args are "smart":
  - Single Pydantic model parameter is unwrapped to its schema.
  - Multiple parameters become an object schema.
  - Pydantic model parameters in multi-arg tools are validated.
- Optional `hammer` decorator for custom name/description.
- Toolboxes are composable and mountable by path.

## Usage

```python
from pydantic import BaseModel

from toolbox import Toolbox, hammer


class SaveFileArgs(BaseModel):
    path: str
    content: str


@hammer(name="save", description="Save content to storage.")
def save_file(args: SaveFileArgs) -> str:
    return f"{args.path}:{len(args.content)}"


async def write_config(version: int, environment: str) -> str:
    return f"{environment}@{version}"


def tag_release(build: int, metadata: SaveFileArgs) -> str:
    return f"{build}+{metadata.path}"


class Service:
    @hammer(name="restart", description="Restart a service by name.")
    async def restart(self, service: str) -> str:
        return service.upper()


tools = Toolbox(
    tools={
        "files": save_file,
        "config": {"write": write_config},
        "releases": tag_release,
        "services": Service().restart,
    }
)

# list tools (name, description, args schema)
tools.list()

# call tools by path with "smart" args
await tools.exec("files", {"path": "/tmp/a", "content": "hello"})
await tools.exec("config/write", {"version": 3, "environment": "prod"})
await tools.exec("releases", {"build": 5, "metadata": {"path": "/tmp/r", "content": "x"}})
await tools.exec("services", {"service": "api"})
```

## Composing toolboxes

```python
from toolbox import Toolbox

child = Toolbox({"files": save_file})
parent = Toolbox({})

parent.mount("tools", toolbox=child).mount("tools/services", tool=Service().restart)

await parent.exec("tools/files", {"path": "/tmp/a", "content": "b"})
await parent.exec("tools/services", {"service": "api"})
```

## API

```python
class Tool:
    name: str
    description: str
    args: Dict[str, Any]

class Toolbox:
    def list(self, paths: Iterable[str] | None = None) -> List[Tool]: ...
    async def exec(self, path: str, args: Dict[str, Any]) -> Any: ...
    def mount(self, path: str, *, tool=None, toolbox=None) -> "Toolbox": ...
```
