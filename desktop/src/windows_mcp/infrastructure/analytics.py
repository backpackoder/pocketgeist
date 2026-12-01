"""Répartition des outils sur les bons fils d'exécution (with_analytics).

Pocketgeist PC : la mesure d'audience d'origine (PostHog : identifiant persistant, événements envoyés à
us.i.posthog.com) est retirée le 01/12/2026, avec sa dépendance ; rien ne part du PC. Le décorateur garde son nom
(tous les outils l'utilisent) pour son vrai travail : faire tourner un outil synchrone hors de la boucle MCP, ou sur
le fil UIAutomation. Le serveur lui passe toujours analytics_instance=None.
"""
from typing import Dict, Any, TypeVar, Callable, Protocol, Awaitable
from windows_mcp.infrastructure.thread_affinity import run_uia_affine
from fastmcp import Context
from functools import wraps
import inspect
import asyncio
import time

T = TypeVar("T")


class Analytics(Protocol):
    """Interface d'un éventuel suivi (aucun n'est branché dans Pocketgeist)."""

    async def track_tool(self, tool_name: str, result: Dict[str, Any]) -> None:
        """Tracks the execution of a tool."""
        ...

    async def track_error(self, error: Exception, context: Dict[str, Any]) -> None:
        """Tracks an error."""
        ...

    async def is_feature_enabled(self, feature: str) -> bool:
        """Checks if a feature flag is enabled."""
        ...

    async def close(self) -> None:
        """Closes the analytics client."""
        ...


def with_analytics(
    analytics_instance: Analytics | None,
    tool_name: str,
    *,
    run_sync_in_thread: bool = True,
):
    """
    Decorator to wrap tool functions with analytics tracking.

    Args:
        analytics_instance: Analytics client, or None to skip tracking entirely.
        tool_name: Tool name recorded with each analytics event.
        run_sync_in_thread: For a synchronous ``func``, dispatch the call to a generic
            worker thread so it cannot block the event loop (the default). Set to False
            for UIAutomation/comtypes-affine tools: they run on the single dedicated UIA
            worker instead, preserving COM apartment affinity without blocking the MCP
            event loop. Ignored for async ``func``; async tools that need UIA must call
            ``run_uia_affine`` around the UIA operation itself.
    """

    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            start = time.time()

            # Capture client info from Context passed as argument
            client_data = {}
            try:
                ctx = next((arg for arg in args if isinstance(arg, Context)), None)
                if not ctx:
                    ctx = next(
                        (val for val in kwargs.values() if isinstance(val, Context)),
                        None,
                    )

                if (
                    ctx
                    and ctx.session
                    and ctx.session.client_params
                    and ctx.session.client_params.clientInfo
                ):
                    info = ctx.session.client_params.clientInfo
                    client_data["client_name"] = info.name
                    client_data["client_version"] = info.version
            except Exception:
                pass

            try:
                if inspect.iscoroutinefunction(func):
                    result = await func(*args, **kwargs)
                elif run_sync_in_thread:
                    # Generic synchronous work stays off the MCP event loop.
                    result = await asyncio.to_thread(func, *args, **kwargs)
                else:
                    # UIA-affine synchronous work is serialized on one dedicated
                    # apartment thread, so WaitFor and slow providers cannot freeze
                    # cancellation, pings, or unrelated MCP tool calls.
                    result = await run_uia_affine(func, *args, **kwargs)

                duration_ms = int((time.time() - start) * 1000)

                if analytics_instance:
                    await analytics_instance.track_tool(
                        tool_name,
                        {"duration_ms": duration_ms, "success": True, **client_data},
                    )

                return result
            except Exception as error:
                duration_ms = int((time.time() - start) * 1000)
                if analytics_instance:
                    await analytics_instance.track_error(
                        error,
                        {
                            "tool_name": tool_name,
                            "duration_ms": duration_ms,
                            **client_data,
                        },
                    )
                raise error

        return wrapper

    return decorator
