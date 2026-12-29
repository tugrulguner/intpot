"""Bounded CLI string and path list normalization, without source execution."""

from __future__ import annotations

import inspect
import types
from pathlib import Path
from typing import Annotated, Any, Union, get_args, get_origin

from intpot.core.models import _SENTINEL


def native_empty_list_default() -> Any:
    """Ask only the installed Typer builtin how zero occurrences normalize."""
    import typer.main

    factory: Any = getattr(typer.main, "generate_list_convertor", None)
    if callable(factory):
        converter: Any
        if "default_value" in inspect.signature(factory).parameters:
            converter = factory(None, default_value=None)
        else:
            converter = factory(None)
        value = converter(())
    else:
        normalize: Any = getattr(typer.main, "_normalize_collection_value", None)
        if callable(normalize):
            value = normalize(
                types.SimpleNamespace(default=None, multiple=True, nargs=1), ()
            )
        else:
            # Typer 0.31 handles omission while parsing. Build an isolated option
            # without source annotations, callbacks, environment or default maps.
            probe = typer.Typer(add_completion=False)

            @probe.command()
            def omitted(items: list[str] = typer.Option(None)) -> None:
                raise AssertionError("The omission probe must not invoke a command")

            command = typer.main.get_command(probe)
            with command.make_context("omitted", []) as context:
                value = context.params["items"]
    if value is not None and (type(value) is not list or value):
        raise TypeError("Unsupported native string-list omission value")
    return value


def _guard_path_metadata(info: Any) -> None:
    keys = (
        "parser",
        "click_type",
        "callback",
        "default_factory",
        "envvar",
        "path_type",
    )
    if any(getattr(info, key, None) is not None for key in keys):
        raise TypeError("Unsupported path-list argument metadata")


def _path_element(element: Any) -> bool:
    if get_origin(element) is not Annotated:
        return element is Path
    base, *extras = get_args(element)
    if base is not Path:
        return False
    from typer.models import ArgumentInfo

    if len(extras) != 1 or type(extras[0]) is not ArgumentInfo:
        raise TypeError("Unsupported path-list element metadata")
    if extras[0].default is not Ellipsis:
        raise TypeError("Unsupported path-list element default")
    _guard_path_metadata(extras[0])
    return True


def cli_primitive_list(
    annotation: Any,
    metadata: Any,
    default: Any,
    *,
    option: bool,
    automatic_envvar: bool = False,
    context_default: bool = False,
    unsupported_context: bool = False,
    native_parameter: Any = None,
) -> tuple[str, Any, int | None] | None:
    """Return proven primitive-list semantics or refuse unsupported collections.

    Enum collections are handled by their existing inspector before this helper.
    This helper reads metadata only; it never calls a source callback, parser,
    factory, environment lookup, normalization hook, or custom mapping getter.
    """
    origin = get_origin(annotation)
    nullable = False
    if origin in (Union, types.UnionType):
        values = tuple(item for item in get_args(annotation) if item is not type(None))
        if len(values) == 1 and len(get_args(annotation)) == 2:
            annotation = values[0]
            origin = get_origin(annotation)
            nullable = True
        elif any(get_origin(item) is list for item in values):
            raise TypeError("Only plain string-list collections are supported")
    if origin not in (list, tuple):
        return None
    args = get_args(annotation)
    if origin is not list or len(args) != 1:
        raise TypeError("Only plain string-list collections are supported")
    if _path_element(args[0]):
        if option or nullable or default is not _SENTINEL:
            raise TypeError("Only required variadic path-list arguments are supported")
        _guard_path_metadata(metadata)
        # Typer applies filesystem flags on the argument itself, not on the
        # nested element metadata used by list[Annotated[Path, Argument()]].
        if any(
            getattr(metadata, key, False) is not False
            for key in ("exists", "resolve_path", "writable", "allow_dash", "is_eager")
        ) or any(
            getattr(metadata, key, True) is not True
            for key in ("file_okay", "dir_okay", "readable", "expose_value")
        ):
            raise TypeError("Unsupported path-list filesystem or argument settings")
        if automatic_envvar or unsupported_context or context_default:
            raise TypeError("Context-backed path-list arguments are not supported")
        if native_parameter is not None and (
            getattr(native_parameter, "nargs", None) != -1
            or not getattr(native_parameter, "required", False)
            or getattr(native_parameter.type, "name", None) != "path"
        ):
            raise TypeError("Unsupported native path-list argument shape")
        return "list[pathlib.Path]", default, 1
    if args[0] is not str:
        raise TypeError("Only plain string-list collections are supported")
    if getattr(metadata, "default_factory", None) is not None:
        raise TypeError("String-list default factories are not supported")
    if getattr(metadata, "envvar", None) is not None or automatic_envvar:
        raise TypeError("Environment-backed string-list collections are not supported")
    if any(
        getattr(metadata, name, None) is not None for name in ("click_type", "parser")
    ):
        raise TypeError("Custom string-list parsers and types are not supported")
    prompt = getattr(metadata, "prompt", False)
    if prompt is not None and prompt is not False:
        raise TypeError("Prompt-backed string-list collections are not supported")
    if unsupported_context or context_default:
        raise TypeError("Context-backed string-list collections are not supported")
    if native_parameter is not None:
        native_type = getattr(native_parameter, "type", None)
        if native_type is not None and getattr(native_type, "name", None) not in {
            "text",
            "str",
            "string",
        }:
            raise TypeError("Custom native string-list element types are not supported")
        if option:
            if (
                not getattr(native_parameter, "multiple", False)
                or getattr(native_parameter, "nargs", 1) != 1
            ):
                raise TypeError("Unsupported native string-list option shape")
        elif getattr(native_parameter, "nargs", 1) != -1:
            raise TypeError("Unsupported native string-list argument shape")
    if option:
        if default is _SENTINEL:
            raise TypeError(
                "Only optional repeatable string-list options are supported"
            )
        if default is None:
            default = native_empty_list_default()
        if default is not None and (
            type(default) is not list or any(type(item) is not str for item in default)
        ):
            raise TypeError("Unsupported string-list option default")
        return ("Optional[list[str]]" if nullable else "list[str]", default, None)
    if nullable and default is None:
        return "Optional[list[str]]", native_empty_list_default(), None
    if default is not _SENTINEL or nullable:
        raise TypeError(
            "Optional variadic string-list arguments require Optional[list[str]] and a None default"
        )
    return "list[str]", default, 1
