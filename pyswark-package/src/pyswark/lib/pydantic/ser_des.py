"""Type-preserving envelopes for Pydantic models.

An envelope is ``{"model": "<module.qualname or family URI>", "contents": {...}}``.
``contents`` is the model's JSON dump. Versioned families store the version
inside ``contents`` and resolve it through the registry. A top-level
``version`` key is accepted and ignored so older envelopes still load.

``fromDict`` imports the module named by ``model``. Only load envelopes from
sources you trust.
"""

import json
from typing import Any

from pydantic import BaseModel as PydanticBaseModel

from pyswark.lib.locate import locate
from pyswark.lib.pydantic.registry import model_uri, registry


def toDict(model: PydanticBaseModel) -> dict[str, Any]:
    return {"model": model_uri(type(model)), "contents": model.model_dump(mode="json")}


def toJson(model: PydanticBaseModel, indent: int | None = 2, **json_kwargs: Any) -> str:
    if "indent" in json_kwargs:
        indent = json_kwargs.pop("indent")
    return json.dumps(toDict(model), indent=indent, **json_kwargs)


def fromJson(loadable: str) -> PydanticBaseModel:
    data = json.loads(loadable)
    if not isinstance(data, dict):
        raise ValueError("serialized model must be a JSON object")
    return fromDict(data)


def fromDict(data: dict[str, Any]) -> PydanticBaseModel:
    if not isSerializedDict(data):
        keys = sorted(data) if isinstance(data, dict) else type(data).__name__
        raise ValueError(f"expected keys 'model' and 'contents', got {keys}")
    uri = data["model"]
    contents = data["contents"]
    if not isinstance(uri, str):
        raise ValueError(f"model must be a string, got {type(uri).__name__}")
    if not isinstance(contents, dict):
        raise ValueError(f"contents must be an object, got {type(contents).__name__}")
    impl = None if registry.is_registered(uri) else locate_model(uri)
    # Importing the module may have just registered the family.
    if registry.is_registered(uri):
        raw_version = contents.get("version")
        version = 0 if raw_version is None else raw_version
        impl = registry.get(uri, version)
    return impl.model_validate(contents)


def isSerializedDict(data: dict[str, Any]) -> bool:
    if not isinstance(data, dict):
        return False
    keys = set(data)
    return "model" in keys and "contents" in keys and keys <= {"model", "contents", "version"}


def locate_model(path: str) -> type[PydanticBaseModel]:
    """Import ``path`` (``module.qualname``, qualname may contain dots)."""
    try:
        obj = locate(path)
    except LookupError as exc:
        raise TypeError(f"could not import a pydantic.BaseModel from {path!r}") from exc
    if isinstance(obj, type) and issubclass(obj, PydanticBaseModel):
        return obj
    raise TypeError(f"{path} resolved to {obj!r}, which is not a pydantic.BaseModel subclass")
