from __future__ import annotations

import inspect
from typing import Any, Callable, Dict, Iterable, List, Optional

from pydantic import BaseModel, ConfigDict, TypeAdapter

from .decorators import _tool_meta


class Tool(BaseModel):
    name: str
    description: str
    args: Dict[str, Any]

    model_config = ConfigDict(extra="forbid", frozen=True)

    def __str__(self) -> str:
        return f"{self.name}: {self.description}\n{self.args}"


class Path(BaseModel):
    path: str

    model_config = ConfigDict(extra="forbid", frozen=True)

    def __str__(self) -> str:
        return self.path


class PathContent(BaseModel):
    source_path: str
    tools: List[Tool]
    paths: List[Path]

    model_config = ConfigDict(extra="forbid", frozen=True)

    def __str__(self) -> str:
        header = self.source_path or "/"
        sections: List[str] = [f"# Path: {header}"]
        if self.tools:
            tool_lines = [str(tool) for tool in self.tools]
            sections.append("## Available Tools\n" + "\n".join(tool_lines))
        if self.paths:
            path_lines = [str(path) for path in self.paths]
            sections.append("## Available sub-paths\n" + "\n".join(path_lines))
        if not self.tools and not self.paths:
            sections.append("## Available Tools\n(None)")
            sections.append("## Available sub-paths\n(None)")
        return "\n\n".join(sections)


class _ParamSpec(BaseModel):
    name: str
    annotation: Any
    default: Any
    model_cls: type[BaseModel] | None

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        arbitrary_types_allowed=True,
    )


class _ToolSpec(BaseModel):
    func: Callable[..., Any]
    mode: str
    params: List[_ParamSpec]
    model_cls: type[BaseModel] | None

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        arbitrary_types_allowed=True,
    )


def _is_model(annotation: Any) -> bool:
    try:
        return issubclass(annotation, BaseModel)
    except TypeError:
        return False


def _schema_for_type(annotation: Any) -> Dict[str, Any]:
    if _is_model(annotation):
        return annotation.model_json_schema()
    try:
        return TypeAdapter(annotation).json_schema()
    except Exception:
        return {}


def _analyze_callable(func: Callable[..., Any]) -> _ToolSpec:
    sig = inspect.signature(func)
    params = []
    for param in sig.parameters.values():
        if param.name in {"self", "cls"}:
            continue
        annotation = param.annotation if param.annotation is not inspect._empty else Any
        model_cls = annotation if _is_model(annotation) else None
        params.append(
            _ParamSpec(
                name=param.name,
                annotation=annotation,
                default=param.default,
                model_cls=model_cls,
            )
        )

    if len(params) == 1 and params[0].model_cls is not None:
        return _ToolSpec(
            func=func,
            mode="single_model",
            params=params,
            model_cls=params[0].model_cls,
        )

    return _ToolSpec(func=func, mode="multi", params=params, model_cls=None)


def _schema_for_params(spec: _ToolSpec) -> Dict[str, Any]:
    if spec.mode == "single_model" and spec.model_cls is not None:
        return spec.model_cls.model_json_schema()

    properties: Dict[str, Any] = {}
    required: List[str] = []
    for param in spec.params:
        properties[param.name] = _schema_for_type(param.annotation)
        if param.default is inspect._empty:
            required.append(param.name)
    schema: Dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


class Toolbox:
    def __init__(self, tools: Dict[str, Any]) -> None:
        self._tools = tools
        self._cache: Dict[Callable[..., Any], _ToolSpec] = {}

    def mount(
        self,
        path: str,
        *,
        tool: Callable[..., Any] | None = None,
        toolbox: "Toolbox" | None = None,
    ) -> "Toolbox":
        if (tool is None) == (toolbox is None):
            raise ValueError("Provide exactly one of tool or toolbox")
        parts = [p for p in path.split("/") if p]
        if not parts:
            raise ValueError("Path must not be empty")
        node: Dict[str, Any] = self._tools
        for part in parts[:-1]:
            next_node = node.get(part)
            if next_node is None:
                next_node = {}
                node[part] = next_node
            if isinstance(next_node, Toolbox):
                next_node = next_node._tools
            if not isinstance(next_node, dict):
                raise ValueError(f"Cannot mount into non-dict path '{part}'")
            node = next_node
        if parts[-1] in node:
            raise ValueError(f"Path '{path}' already exists")
        node[parts[-1]] = tool if tool is not None else toolbox
        return self

    def list(self, paths: Optional[Iterable[str]] = None) -> List[PathContent]:
        if paths:
            listings: List[PathContent] = []
            for path in paths:
                if not path:
                    raise ValueError("Path must not be empty")
                try:
                    node = self._resolve_node(path)
                except KeyError as exc:
                    raise ValueError(f"Unknown path: {path}") from exc
                tools, sub_paths = self._list_entries(path, node)
                listings.append(
                    PathContent(source_path=path, tools=tools, paths=sub_paths)
                )
            return listings

        node = self._resolve_node("")
        tools, sub_paths = self._list_entries("", node)
        return [PathContent(source_path="", tools=tools, paths=sub_paths)]

    async def exec(self, path: str, args: Dict[str, Any]) -> Any:
        try:
            node = self._resolve_node(path)
        except KeyError as exc:
            raise ValueError(f"Unknown path: {path}") from exc
        if not callable(node):
            raise ValueError(f"Path '{path}' is not a callable tool")
        spec = self._spec_for(node)
        if spec.mode == "single_model":
            model_cls = spec.model_cls
            if model_cls is None:
                raise ValueError(f"Tool '{path}' missing model spec")
            value = args
            if not isinstance(value, model_cls):
                value = model_cls(**args)
            result = node(value)
        else:
            kwargs: Dict[str, Any] = {}
            for param in spec.params:
                if param.name in args:
                    value = args[param.name]
                    if param.model_cls is not None and not isinstance(
                        value, param.model_cls
                    ):
                        value = param.model_cls(**value)
                    kwargs[param.name] = value
                elif param.default is not inspect._empty:
                    kwargs[param.name] = param.default
                else:
                    raise ValueError(
                        f"Missing required arg '{param.name}' for tool '{path}'"
                    )
            result = node(**kwargs)

        if inspect.isawaitable(result):
            return await result
        return result

    def as_tools(self) -> List[Any]:
        try:
            from agents import FunctionTool, function_tool
        except ImportError as exc:  # pragma: no cover - handled at runtime
            msg = (
                "The 'agents' package is required to convert toolbox entries to tools. "
                "Install 'openai-agents' to enable this functionality."
            )
            raise RuntimeError(msg) from exc

        # TODO: fill in tool name + description for list_tool.
        list_name = "list_toolbox_tools"
        list_description = "View tools and paths in toolbox."
        # TODO: fill in tool name + description for exec_tool.
        exec_name = "exec_toolbox_tool"
        exec_description = "Execute a tool in the toolbox."

        async def list_tools(paths: List[str] | None = None) -> str:
            try:
                listings = self.list(paths)
                return "\n\n".join(str(listing) for listing in listings)
            except Exception as exc:
                return f"Error: {exc}"

        async def exec_tool(path: str, args: dict[str, Any]) -> str:
            try:
                result = await self.exec(path, args)
                return str(result)
            except Exception as exc:
                return f"Error: {exc}"

        list_tool = function_tool(
            list_tools,
            name_override=list_name,
            description_override=list_description,
        )
        exec_tool = function_tool(
            exec_tool,
            name_override=exec_name,
            description_override=exec_description,
            strict_mode=False,
        )

        if not isinstance(list_tool, FunctionTool):  # pragma: no cover
            raise TypeError("function_tool returned a decorator unexpectedly")
        if not isinstance(exec_tool, FunctionTool):  # pragma: no cover
            raise TypeError("function_tool returned a decorator unexpectedly")

        return [list_tool, exec_tool]

    def _resolve_node(self, path: str) -> Any:
        parts = [p for p in path.split("/") if p] if path else []
        node: Any = self._tools
        for part in parts:
            if isinstance(node, Toolbox):
                node = node._tools
            if not isinstance(node, dict) or part not in node:
                raise KeyError(f"Unknown path: {path}")
            node = node[part]
        return node

    def _list_entries(self, base: str, node: Any) -> tuple[List[Tool], List[Path]]:
        if callable(node):
            spec = self._spec_for(node)
            name, description = _tool_meta(node)
            return [
                Tool(
                    name=name,
                    description=description,
                    args=_schema_for_params(spec),
                )
            ], []

        if isinstance(node, Toolbox):
            node = node._tools

        if isinstance(node, dict):
            tools: List[Tool] = []
            paths: List[Path] = []
            for name, value in node.items():
                next_path = f"{base}/{name}" if base else name
                if callable(value):
                    spec = self._spec_for(value)
                    tool_name, description = _tool_meta(value)
                    tools.append(
                        Tool(
                            name=tool_name,
                            description=description,
                            args=_schema_for_params(spec),
                        )
                    )
                else:
                    paths.append(Path(path=next_path))
            return tools, paths

        return [], [Path(path=base)] if base else []

    def _spec_for(self, func: Callable[..., Any]) -> _ToolSpec:
        if func not in self._cache:
            self._cache[func] = _analyze_callable(func)
        return self._cache[func]


__all__ = ["Path", "PathContent", "Tool", "Toolbox"]


def main() -> None:
    print("toolbox")
