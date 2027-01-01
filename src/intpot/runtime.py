"""Runtime framework: define tools once, serve as CLI, API, or MCP."""

from __future__ import annotations

import asyncio
import copy
import functools
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from intpot.core.inspectors._utils import (
    extract_function_body,
    extract_source_imports,
    python_return_type_name,
    python_type_name,
)
from intpot.core.models import (
    _SENTINEL,
    ApplicationSchema,
    ParameterInfo,
    SourceType,
    ToolInfo,
    sanitize_identifier,
)
from intpot.core.provenance import callable_source_metadata
from intpot.core.transforms import bind_global_name


@dataclass
class RegisteredTool:
    """A function registered via @app.tool(), bundled with its metadata."""

    func: Callable[..., Any]
    info: ToolInfo


def _copy_compatibility_default(value: Any) -> Any:
    """Copy a default when possible, retaining opaque identity when it is not."""
    try:
        return copy.deepcopy(value)
    except Exception:
        return value


def _copy_tool_info(info: ToolInfo) -> ToolInfo:
    """Detach compatibility metadata without rejecting opaque parameter defaults."""
    return ToolInfo(
        name=info.name,
        description=info.description,
        parameters=[
            ParameterInfo(
                name=parameter.name,
                type_annotation=parameter.type_annotation,
                default=_copy_compatibility_default(parameter.default),
                description=parameter.description,
                param_source=parameter.param_source,
                placement=parameter.placement,
                binding_name=parameter.binding_name,
                interface_name=parameter.interface_name,
                aliases=list(parameter.aliases),
                minimum=parameter.minimum,
                maximum=parameter.maximum,
                unsupported_numeric_range=parameter.unsupported_numeric_range,
                unsupported_api_numeric_range=parameter.unsupported_api_numeric_range,
                unsupported_mcp_numeric_range=parameter.unsupported_mcp_numeric_range,
                string_enum=parameter.string_enum,
                informational_callback=parameter.informational_callback,
                minimum_items=parameter.minimum_items,
                path_checks=parameter.path_checks,
            )
            for parameter in info.parameters
        ],
        return_type=info.return_type,
        http_method=info.http_method,
        function_body=info.function_body,
        is_async=info.is_async,
        route_path=info.route_path,
        operation_id=info.operation_id,
        route_summary=info.route_summary,
        route_description=info.route_description,
        route_tags=list(info.route_tags),
        route_deprecated=info.route_deprecated,
        dependencies=list(info.dependencies),
        source_imports=list(info.source_imports),
        source_location=info.source_location,
        support_source_locations=dict(info.support_source_locations),
        source_digest=info.source_digest,
        support_source_digests=dict(info.support_source_digests),
        interface_name=info.interface_name,
    )


class App:
    """Universal app: register tools once, serve as CLI, API, or MCP.

    Example::

        from intpot import App

        app = App("my-app")

        @app.tool()
        def greet(name: str, greeting: str = "Hello") -> str:
            \"\"\"Greet someone.\"\"\"
            return f"{greeting}, {name}!"

        app.serve(mode="cli")
    """

    def __init__(self, name: str = "intpot-app") -> None:
        self.name = name
        self._tools: list[RegisteredTool] = []

    def __repr__(self) -> str:
        count = len(self._tools)
        return f"App({self.name!r}, tools={count})"

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        self._name = value
        self.__dict__.pop("schema", None)

    def tool(
        self, *, name: str | None = None, description: str | None = None
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator to register a function as a tool.

        Args:
            name: Override the tool name (defaults to function name).
            description: Override the tool description (defaults to docstring).

        Raises:
            ValueError: If the function has ``*args`` or ``**kwargs`` parameters,
                which cannot be exposed consistently across all three modes.
        """

        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            info = _build_tool_info(
                func, name_override=name, description_override=description
            )
            self._tools.append(RegisteredTool(func=func, info=info))
            self.__dict__.pop("schema", None)
            return func

        return decorator

    @functools.cached_property
    def schema(self) -> ApplicationSchema:
        """Return a stable snapshot, invalidated by registrations or renaming."""
        return ApplicationSchema.from_tools(
            name=self.name,
            source_type=SourceType.PYTHON,
            tools=(tool.info for tool in self._tools),
        )

    @property
    def tools(self) -> list[ToolInfo]:
        """Return copied compatibility metadata without requiring schema support.

        Opaque defaults that cannot be copied remain available by identity.
        """
        return [_copy_tool_info(tool.info) for tool in self._tools]

    def eject(self, target: str) -> str:
        """Generate standalone code for the given target framework.

        Args:
            target: One of "cli", "mcp", "api".

        Returns:
            Generated Python source code as a string.
        """
        generators = {
            "cli": "intpot.core.generators.cli.CLIGenerator",
            "mcp": "intpot.core.generators.mcp.MCPGenerator",
            "api": "intpot.core.generators.api.APIGenerator",
        }
        if target not in generators:
            raise ValueError(f"Unknown target '{target}', expected: cli, mcp, api")

        # Lazy import to avoid pulling in all generators at import time
        module_path, class_name = generators[target].rsplit(".", 1)
        import importlib

        mod = importlib.import_module(module_path)
        generator_cls = getattr(mod, class_name)
        return generator_cls().generate(self.schema)

    def serve(self, mode: str, *, host: str = "127.0.0.1", port: int = 8000) -> None:
        """Serve the registered tools in the specified mode.

        Args:
            mode: One of "cli", "api", "mcp".
            host: Host for API mode (default "127.0.0.1" — loopback only; pass
                "0.0.0.0" to expose the server on the network).
            port: Port for API mode (default 8000).
        """
        if not self._tools:
            raise RuntimeError("No tools registered. Use @app.tool() to add tools.")

        if mode == "cli":
            self._serve_cli()
        elif mode == "api":
            self._serve_api(host, port)
        elif mode == "mcp":
            self._serve_mcp()
        else:
            raise ValueError(f"Unknown mode '{mode}', expected: cli, api, mcp")

    def _serve_cli(self) -> None:
        from intpot.runtime_builders import build_typer_app

        cli_app = build_typer_app(self.name, self._tools)
        cli_app()

    def _serve_api(self, host: str, port: int) -> None:
        from intpot.runtime_builders import build_fastapi_app

        try:
            import uvicorn
        except ImportError:
            raise ModuleNotFoundError(
                "uvicorn is required for API serving. Install it with: pip install intpot[api]"
            ) from None

        api_app = build_fastapi_app(self.name, self._tools)
        uvicorn.run(api_app, host=host, port=port)  # type: ignore[arg-type]

    def _serve_mcp(self) -> None:
        from intpot.runtime_builders import build_fastmcp_app

        mcp_app = build_fastmcp_app(self.name, self._tools)
        mcp_app.run()


def _build_tool_info(
    func: Callable[..., Any],
    *,
    name_override: str | None = None,
    description_override: str | None = None,
) -> ToolInfo:
    """Build a ToolInfo from a plain Python function."""
    interface_name = name_override or func.__name__
    tool_name = sanitize_identifier(interface_name)
    description = (
        description_override
        if description_override is not None
        else (inspect.getdoc(func) or "")
    )
    is_async = asyncio.iscoroutinefunction(func)

    # Extract parameters from signature + type hints
    sig = inspect.signature(func)
    for param in sig.parameters.values():
        if param.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ):
            raise ValueError(
                f"Tool {tool_name!r} has variadic parameter {param.name!r}; "
                "variadic parameters cannot be exposed consistently across "
                "CLI, API, and MCP modes"
            )
    try:
        hints = _safe_get_type_hints(func)
    except Exception:
        hints = {}

    parameters: list[ParameterInfo] = []
    for param_name, param in sig.parameters.items():
        # Type annotation
        if param_name in hints:
            type_str = python_type_name(hints[param_name])
        elif param.annotation is not inspect.Parameter.empty:
            type_str = python_type_name(param.annotation)
        else:
            type_str = "str"

        # Default value
        if param.default is inspect.Parameter.empty:
            default: Any = _SENTINEL
        else:
            default = param.default

        parameters.append(
            ParameterInfo(
                name=param_name,
                type_annotation=type_str,
                default=default,
            )
        )

    # Return type. `-> None` and "no annotation" are different answers, and
    # collapsing both to "str" made every ejected FastAPI endpoint 500.
    return_hint = hints.get("return", sig.return_annotation)
    return_type = python_return_type_name(return_hint)

    # Extract function body and imports for eject
    function_body = extract_function_body(func)
    if function_body:
        function_body = bind_global_name(
            function_body,
            tuple(sig.parameters),
            func.__name__,
            tool_name,
            is_async=is_async,
        )
    source_imports = extract_source_imports(func)

    return ToolInfo(
        name=tool_name,
        interface_name=interface_name,
        description=description,
        parameters=parameters,
        return_type=return_type,
        is_async=is_async,
        function_body=function_body,
        source_imports=source_imports,
        **callable_source_metadata(func),
    )


def _safe_get_type_hints(func: Callable[..., Any]) -> dict[str, Any]:
    """Get type hints, falling back gracefully."""
    try:
        return inspect.get_annotations(func, eval_str=True)
    except Exception:
        return inspect.get_annotations(func, eval_str=False)
