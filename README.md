# toolbox

- utility to expose tools to LLM models via virtual filesystem
- avoid bloating context by giving models the ability to search tools


## install

```bash
uv add "toolbox @ git+https://github.com/anishxyz/toolbox"
```

## quickstart
```python
from toolbox import Toolbox


def hello(name: str) -> str:
    return f"hello {name}"


toolbox = Toolbox({"hello": hello})
print(toolbox.list()[0])
print(await toolbox.exec("hello", {"name": "world"}))
```

## example usage
```python
from toolbox import Toolbox


class GoogleDocsService:
    async def create_document(self, title: str, content: str) -> str:
        return f"doc:{title}:{len(content)}"

    async def append_text(self, doc_id: str, content: str) -> str:
        return f"{doc_id}+{len(content)}"

    async def list_documents(self, query: str | None = None) -> list[str]:
        return ["doc_1", "doc_2"]


async def post_message(channel: str, text: str) -> str:
    return f"{channel}:{len(text)}"


docs = GoogleDocsService()
toolbox = Toolbox(
    tools={
        "google_docs": {
            "create_document": docs.create_document,
            "append_text": docs.append_text,
            "list_documents": docs.list_documents,
        },
        "post_message": post_message,
    }
)

# list top-level paths + tools
root_listing = toolbox.list()
print(root_listing[0])
# # Path: /
# ## Available Tools
# post_message:
# {'type': 'object', 'properties': {'channel': {'type': 'string'}, 'text': {'type': 'string'}}, 'required': ['channel', 'text']}
# ## Available sub-paths
# google_docs

# list specific path entries
docs_listing = toolbox.list(paths=["google_docs"])[0]
print(docs_listing)
# # Path: google_docs
# ## Available Tools
# create_document:
# {'type': 'object', 'properties': {'title': {'type': 'string'}, 'content': {'type': 'string'}}, 'required': ['title', 'content']}
# append_text:
# {'type': 'object', 'properties': {'doc_id': {'type': 'string'}, 'content': {'type': 'string'}}, 'required': ['doc_id', 'content']}
# list_documents:
# {'type': 'object', 'properties': {'query': {'anyOf': [{'type': 'string'}, {'type': 'null'}], 'default': None, 'title': 'Query'}}, 'title': 'ListDocumentsArgs', 'type': 'object'}

result = await toolbox.exec(
    "google_docs/create_document",
    {"title": "Spec", "content": "hello"},
)
print(result)
# doc:Spec:5
```

## tool descriptions
Two ways to attach descriptions:

```python
from toolbox import Toolbox, hammer


@hammer(name="summarize", description="Summarize a document by id.")
async def summarize_doc(doc_id: str) -> str:
    return f"summary:{doc_id}"


class NotesService:
    async def list_notes(self, user_id: str) -> list[str]:
        """List notes for a user."""
        return ["note_1", "note_2"]


toolbox = Toolbox(
    tools={
        "summarize_doc": summarize_doc,
        "list_notes": NotesService().list_notes,
    }
)

print(toolbox.list()[0])
# # Path: /
# ## Available Tools
# summarize: Summarize a document by id.
# {'type': 'object', 'properties': {'doc_id': {'type': 'string'}}, 'required': ['doc_id']}
# list_notes: List notes for a user.
# {'type': 'object', 'properties': {'user_id': {'type': 'string'}}, 'required': ['user_id']}
# ## Available sub-paths
# (None)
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


def hello(name: str) -> str:
    return f"hello {name}"


toolbox = Toolbox(tools={"hello": hello})

agent = Agent(
    name="Toolbox agent",
    instructions="Use the toolbox tools to list or execute actions.",
    tools=toolbox.as_tools(),
)

result = await Runner.run(agent, input="Say hello.")
print(result.final_output)
```

If you already have `FunctionTool` objects (for example, from another SDK), you can mount them directly:

```python
from agents import function_tool

from toolbox import Toolbox


@function_tool
def greet(name: str) -> str:
    return f"hi {name}"


toolbox = Toolbox(tools={"greet": greet})
```
