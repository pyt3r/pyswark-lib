"""Version-family registry and model URI resolution.

A family is the set of classes that share one model URI. The URI is
``__MODEL_URI__`` when a class in the MRO sets it, otherwise the
``module.qualname`` of the nearest class with ``__VERSION__ == 0``.
"""

from threading import Lock


def class_path(cls: type) -> str:
    return f"{cls.__module__}.{cls.__qualname__}"


def is_versioned(cls: type) -> bool:
    """Whether some class in the MRO declares ``__VERSION__`` itself."""
    return any("__VERSION__" in klass.__dict__ for klass in cls.__mro__)


def declared_model_uri(cls: type) -> str | None:
    """``__MODEL_URI__`` set on ``cls`` or a base, ignoring the empty default."""
    for klass in cls.__mro__:
        if "__MODEL_URI__" not in klass.__dict__:
            continue
        uri = klass.__dict__["__MODEL_URI__"]
        if isinstance(uri, str) and uri:
            return uri
    return None


def version_anchor(cls: type) -> type | None:
    """Nearest MRO class that declares ``__VERSION__ == 0``."""
    for klass in cls.__mro__:
        if klass.__dict__.get("__VERSION__") == 0:
            return klass
    return None


def model_uri(cls: type) -> str:
    """Family URI for a versioned class, otherwise ``module.qualname``.

    A sibling version that does not subclass the anchor must share an
    explicit ``__MODEL_URI__`` through itself or a common base.
    """
    if not is_versioned(cls):
        return class_path(cls)
    declared = declared_model_uri(cls)
    if declared is not None:
        return declared
    anchor = version_anchor(cls)
    if anchor is None:
        raise TypeError(
            f"{class_path(cls)} has no version anchor "
            "(inherit a class with __VERSION__ = 0 or set __MODEL_URI__)"
        )
    return class_path(anchor)


class ModelVersionRegistry:
    """Process-local map of model URI and version to implementation class."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._families: dict[str, dict[int, type]] = {}

    def register(self, model_uri: str, version: int, impl_cls: type) -> None:
        """Record ``impl_cls`` as ``version`` of ``model_uri``.

        Re-registering the same ``module.qualname`` replaces the entry, so a
        notebook cell can be re-run. A different class at an existing version
        raises ``ValueError``.
        """
        with self._lock:
            versions = self._families.setdefault(model_uri, {})
            existing = versions.get(version)
            if existing is not None and existing is not impl_cls:
                if class_path(existing) != class_path(impl_cls):
                    raise ValueError(
                        f"Duplicate version registration for {model_uri!r} version {version}: "
                        f"{class_path(existing)} vs {class_path(impl_cls)}"
                    )
            versions[version] = impl_cls

    def get(self, model_uri: str, version: int) -> type:
        with self._lock:
            versions = self._require(model_uri)
            impl_cls = versions.get(version)
            if impl_cls is None:
                raise ValueError(f"Unknown version {version} for versioned model {model_uri!r}")
            return impl_cls

    def latest_version(self, model_uri: str) -> int:
        with self._lock:
            return max(self._require(model_uri))

    def versions(self, model_uri: str) -> dict[int, str]:
        """Version number to ``module.qualname`` of the implementation."""
        with self._lock:
            versions = self._require(model_uri)
            return {version: class_path(impl_cls) for version, impl_cls in sorted(versions.items())}

    def anchor(self, model_uri: str) -> type:
        """The ``__VERSION__ == 0`` class for a family."""
        return self.get(model_uri, 0)

    def is_registered(self, model_uri: str) -> bool:
        with self._lock:
            return model_uri in self._families

    def clear(self) -> None:
        """Drop every family. Tests use this; running code should not."""
        with self._lock:
            self._families.clear()

    def _require(self, model_uri: str) -> dict[int, type]:
        versions = self._families.get(model_uri)
        if not versions:
            raise ValueError(
                f"Unknown versioned model {model_uri!r} (not registered; import defining module)"
            )
        return versions


registry = ModelVersionRegistry()
