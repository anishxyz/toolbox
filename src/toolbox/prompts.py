from __future__ import annotations

TOOLBOX_PROMPT = """You have access to a toolbox with tools. You can discover tools and use them via:

## list_toolbox_tools
- Args: paths (optional list of strings). Use to list tools and sub-paths. If a path is a tool leaf, the tool's full argument schema is returned.
- Example (`list_toolbox_tools(paths=["/"])`):
{list_example}

## exec_toolbox_tool
- Args: path (string), args (object). Use to execute a toolbox tool at the given path with args matching the schema.

Use list_toolbox_tools to discover paths, then call exec_toolbox_tool to run tools.
"""
