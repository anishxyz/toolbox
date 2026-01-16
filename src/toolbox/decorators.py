from __future__ import annotations

import inspect
from typing import Any, Callable

_NAME_ATTR = "__toolbox_name__"
_DESC_ATTR = "__toolbox_description__"


def hammer(*, name: str | None = None, description: str | None = None) -> Callable:
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        setattr(func, _NAME_ATTR, name)
        setattr(func, _DESC_ATTR, description)
        return func

    return decorator


def _tool_meta(func: Callable[..., Any]) -> tuple[str, str]:
    target = func.__func__ if inspect.ismethod(func) else func
    custom_name = getattr(target, _NAME_ATTR, None)
    custom_desc = getattr(target, _DESC_ATTR, None)
    name = custom_name if custom_name not in {None, ""} else func.__name__
    if custom_desc is None:
        description = inspect.getdoc(func) or ""
    else:
        description = custom_desc
    return name, description
