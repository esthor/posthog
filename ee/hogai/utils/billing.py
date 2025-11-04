import asyncio
from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar, cast

T = TypeVar("T")


def set_billable(config: dict[str, Any], is_billable: bool) -> None:
    """
    Set the $ai_billable flag for this specific invocation.
    """
    if "metadata" not in config:
        config["metadata"] = {}
    config["metadata"]["$ai_billable"] = is_billable


def is_billable(name: str) -> bool:
    """
    Central place to decide billing policy for nodes and tools.
    Determines whether a node or tool invocation should be billable based on its name.
    If a tool is coming from root_tools, it has to be added to the excluded list if needed.
    """
    excluded = {"session_summarization", "search"}
    return name not in excluded


def billable(func: Callable[..., T] | None = None, *, is_billable: bool = True) -> Callable[..., T]:
    """Decorator to explicitly mark node methods as billable or non-billable.

    By default, @billable means "this IS billable" (is_billable=True).
    Omission of the decorator is equivalent to is_billable=False

    Usage:
        @billable  # This IS billable (default)
        async def arun(self, state, config):
            ...

        @billable(is_billable=False)  # This is NOT billable (explicit)
        async def arun(self, state, config):
            ...

    The config parameter is expected to be in kwargs or as the last positional arg.
    """

    def decorator(f: Callable[..., T]) -> Callable[..., T]:
        @wraps(f)
        async def async_wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
            config = kwargs.get("config")
            if config is None and args:
                config = args[-1]

            if config is not None:
                set_billable(cast(dict[str, Any], config), is_billable=is_billable)
            return await f(self, *args, **kwargs)

        @wraps(f)
        def sync_wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
            config = kwargs.get("config")
            if config is None and args:
                config = args[-1]

            if config is not None:
                set_billable(cast(dict[str, Any], config), is_billable=is_billable)
            return f(self, *args, **kwargs)

        # Return appropriate wrapper based on whether function is async
        if asyncio.iscoroutinefunction(f):
            return cast(Callable[..., T], async_wrapper)
        else:
            return cast(Callable[..., T], sync_wrapper)

    # Handle both @billable and @billable(...) syntax
    if func is None:
        # Called with arguments: @billable(is_billable=False)
        return decorator  # type: ignore
    else:
        # Called without arguments: @billable
        return decorator(func)
