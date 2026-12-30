"""BaseModel with a type-preserving envelope and optional version families.

Unversioned subclasses keep ``version`` unset, and that unset value is left
out of the dump. Families declare ``__VERSION__`` on each implementation.
The anchor is ``__VERSION__ == 0``. Constructing the anchor builds the latest
registered version; passing ``version=n`` builds that implementation.

Validation through the anchor, including a field typed as the anchor, accepts
any member of the family. Input with a ``version`` builds that implementation,
input without one builds v0, and each member is serialized with its own class.
A field typed as a later implementation accepts only that implementation.
"""

import hashlib
import json
from typing import Any, ClassVar, Self

from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, Field, GetCoreSchemaHandler, model_validator
from pydantic_core import core_schema

from pyswark.lib.pydantic.registry import is_versioned, model_uri, registry
from pyswark.lib.pydantic.ser_des import fromDict, fromJson, toDict, toJson

_FAMILY_SCHEMA_MARKER = "pyswark_version_family"


def _exclude_unset_version(value: int | None) -> bool:
    return value is None


def _declared_version(cls: type) -> int | None:
    for klass in cls.__mro__:
        if "__VERSION__" in klass.__dict__:
            return klass.__dict__["__VERSION__"]
    return None


def _is_later_member(value: Any, uri: str) -> bool:
    """Whether ``value`` is an instance of a non-anchor member of family ``uri``."""
    if not isinstance(value, PydanticBaseModel):
        return False
    cls = type(value)
    version = _declared_version(cls)
    return version is not None and version != 0 and model_uri(cls) == uri


def _family_schema(uri: str, schema: core_schema.CoreSchema) -> core_schema.CoreSchema:
    """Wrap an anchor's schema so it validates and serializes the whole family."""
    if schema["type"] == "definition-ref" or _FAMILY_SCHEMA_MARKER in schema.get("metadata", {}):
        return schema

    def validate(value: Any, handler: Any, info: core_schema.ValidationInfo) -> Any:
        if _is_later_member(value, uri):
            return value
        if isinstance(value, dict):
            version = value.get("version")
            if version is not None and version != 0:
                try:
                    impl = registry.get(uri, version)
                except TypeError as exc:
                    raise ValueError(
                        f"Unknown version {version!r} for versioned model {uri!r}"
                    ) from exc
                return impl.model_validate(value, context=info.context)
        return handler(value)

    def serialize(value: Any, handler: Any, info: core_schema.SerializationInfo) -> Any:
        if not _is_later_member(value, uri):
            return handler(value)
        return type(value).__pydantic_serializer__.to_python(
            value,
            mode=info.mode,
            include=info.include,
            exclude=info.exclude,
            by_alias=info.by_alias,
            exclude_unset=info.exclude_unset,
            exclude_defaults=info.exclude_defaults,
            exclude_none=info.exclude_none,
            exclude_computed_fields=info.exclude_computed_fields,
            round_trip=info.round_trip,
            serialize_as_any=info.serialize_as_any,
            context=info.context,
        )

    # Repeated and recursive references resolve through ``ref``, so it has to
    # name the wrapper.
    inner: Any = dict(schema)
    ref = inner.pop("ref", None)
    metadata = {**inner.get("metadata", {}), _FAMILY_SCHEMA_MARKER: True}
    return core_schema.with_info_wrap_validator_function(
        validate,
        inner,
        ref=ref,
        metadata=metadata,
        serialization=core_schema.wrap_serializer_function_ser_schema(
            serialize, info_arg=True, schema=inner
        ),
    )


class VersionedModelMetaclass(type(PydanticBaseModel)):
    """Route anchor and explicit ``version=`` construction to the implementation."""

    def __call__(cls, *args: Any, **kwargs: Any) -> Any:
        routed = cls._routeConstructionClass(kwargs)
        if routed is not None:
            return routed(*args, **kwargs)
        return super().__call__(*args, **kwargs)


class BaseModel(PydanticBaseModel, metaclass=VersionedModelMetaclass):
    """DTO base. Unknown fields are rejected.

    Private attributes are allowed: ``PrivateAttr``, ``_name`` defaults, and an
    undeclared ``_name`` assigned after construction. Declared ones are omitted
    from ``toDict`` and ``toJson``, so a round trip restores their defaults,
    and they participate in ``==``. An undeclared attribute does not.
    """

    model_config = ConfigDict(extra="forbid")

    __MODEL_URI__: ClassVar[str | None] = None

    version: int | None = Field(default=None, exclude_if=_exclude_unset_version)

    def toJson(self, indent: int | None = 2, **kw: Any) -> str:
        return toJson(self, indent=indent, **kw)

    @classmethod
    def fromJson(cls, loadable: str) -> Self:
        result = fromJson(loadable)
        cls._checkLoaded(result)
        return result  # type: ignore[return-value]

    def toDict(self) -> dict[str, Any]:
        return toDict(self)

    @classmethod
    def fromDict(cls, data: dict[str, Any]) -> Self:
        result = fromDict(data)
        cls._checkLoaded(result)
        return result  # type: ignore[return-value]

    @classmethod
    def getModelUri(cls) -> str:
        return model_uri(cls)

    @classmethod
    def getUri(cls) -> str:
        return cls.getModelUri()

    @classmethod
    def isVersioned(cls) -> bool:
        return is_versioned(cls)

    @classmethod
    def isVersionedFamily(cls) -> bool:
        return cls.isVersioned()

    @classmethod
    def getVersions(cls) -> dict[int, str]:
        return registry.versions(cls.getModelUri())

    @classmethod
    def getImplementationClass(cls, version: int) -> type:
        return registry.get(cls.getModelUri(), version)

    @classmethod
    def getLatestImplementationClass(cls) -> type:
        uri = cls.getModelUri()
        return registry.get(uri, registry.latest_version(uri))

    def cloneAsVersion(self, version: int) -> Self:
        impl = type(self).getImplementationClass(version)
        data = self.model_dump()
        data["version"] = version
        return impl.model_validate(data)

    def cloneAsVersionLatest(self) -> Self:
        uri = type(self).getModelUri()
        return self.cloneAsVersion(registry.latest_version(uri))

    def signature(self) -> str:
        """SHA-256 of the canonical envelope. None fields are part of the hash."""
        payload = toDict(self)
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @classmethod
    def _checkLoaded(cls, result: PydanticBaseModel) -> None:
        if cls is BaseModel or isinstance(result, cls):
            return
        result_type = type(result)
        same_family = (
            is_versioned(cls)
            and is_versioned(result_type)
            and model_uri(result_type) == model_uri(cls)
        )
        if same_family:
            return
        expected = model_uri(cls)
        actual = model_uri(result_type)
        raise TypeError(f"{cls.__qualname__}.fromJson expected {expected}, got {actual}")

    @classmethod
    def _isVersionAnchor(cls) -> bool:
        return cls.__dict__.get("__VERSION__") == 0

    @classmethod
    def _routeConstructionClass(cls, kwargs: dict[str, Any]) -> type | None:
        if "version" in kwargs and kwargs["version"] is not None:
            try:
                impl = cls.getImplementationClass(kwargs["version"])
            except (ValueError, TypeError):
                return None
            return impl if impl is not cls else None
        if cls._isVersionAnchor():
            try:
                impl = cls.getLatestImplementationClass()
            except (ValueError, TypeError):
                return None
            return impl if impl is not cls else None
        return None

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "__VERSION__" not in cls.__dict__:
            return
        registry.register(model_uri(cls), cls.__dict__["__VERSION__"], cls)

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source: Any, handler: GetCoreSchemaHandler
    ) -> core_schema.CoreSchema:
        schema = handler(source)
        if not cls._isVersionAnchor():
            return schema
        return _family_schema(model_uri(cls), schema)

    @model_validator(mode="before")
    @classmethod
    def _apply_version(cls, data: Any) -> Any:
        if not isinstance(data, dict) or "__VERSION__" not in cls.__dict__:
            return data
        expected = cls.__dict__["__VERSION__"]
        if "version" not in data or data["version"] is None:
            return {**data, "version": expected}
        if data["version"] != expected:
            raise ValueError(
                f"{cls.__qualname__} expects version {expected}, got {data['version']}"
            )
        return data
