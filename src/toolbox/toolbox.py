from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional

from pydantic import BaseModel, TypeAdapter

from .decorators import _tool_meta


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: Dict[str, Any]


@dataclass(frozen=True)
class _ParamSpec:
    name: str
    annotation: Any
    default: Any
    model_cls: type[BaseModel] | None


@dataclass(frozen=True)
class _ToolSpec:
    func: Callable[..., Any]
    mode: str
    params: List[_ParamSpec]
    model_cls: type[BaseModel] | None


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
        params.append(_ParamSpec(param.name, annotation, param.default, model_cls))

    if len(params) == 1 and params[0].model_cls is not None:
        return _ToolSpec(
            func=func, mode="single_model", params=params, model_cls=params[0].model_cls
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

    def list(self, paths: Optional[Iterable[str]] = None) -> List[Tool]:
        if paths:
            tools: List[Tool] = []
            for path in paths:
                if not path:
                    raise ValueError("Path must not be empty")
                try:
                    node = self._resolve_node(path)
                except KeyError as exc:
                    raise ValueError(f"Unknown path: {path}") from exc
                if not callable(node):
                    raise ValueError(f"Path '{path}' is not a callable tool")
                spec = self._spec_for(node)
                name, description = _tool_meta(node)
                tools.append(
                    Tool(name=name, description=description, args=_schema_for_params(spec))
                )
            return tools

        tools: List[Tool] = []
        node = self._resolve_node("")
        tools.extend(self._collect_tools(node))
        return tools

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

    def _collect_tools(self, node: Any) -> List[Tool]:
        if callable(node):
            spec = self._spec_for(node)
            name, description = _tool_meta(node)
            return [
                Tool(
                    name=name,
                    description=description,
                    args=_schema_for_params(spec),
                )
            ]

        if isinstance(node, dict):
            tools: List[Tool] = []
            for value in node.values():
                tools.extend(self._collect_tools(value))
            return tools

        if isinstance(node, Toolbox):
            return self._collect_tools(node._tools)

        return []

    def _spec_for(self, func: Callable[..., Any]) -> _ToolSpec:
        if func not in self._cache:
            self._cache[func] = _analyze_callable(func)
        return self._cache[func]


__all__ = ["Tool", "Toolbox"]


def main() -> None:
    print("toolbox")
