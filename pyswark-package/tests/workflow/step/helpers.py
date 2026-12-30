from typing import ClassVar

from pyswark.lib.pydantic import base
from pyswark.workflow.step.model import IODef, StepModel


class AddModel(StepModel):
    a: int
    b: int

    def execute(self):
        return self.Return({"c": self.a + self.b})


class ModelD(base.BaseModel):
    d: int


class ModelInput(base.BaseModel):
    key: str
    v: int


class SignatureAddModel(StepModel):
    a: ModelInput
    b: ModelInput

    def execute(self):
        return self.Return({"c": ModelD(d=self.a.v + self.b.v)})


class HtmlOutModel(StepModel):
    uri: str

    ioDefs: ClassVar[dict[str, IODef]] = {
        "html": IODef(extension="html"),
    }

    def execute(self):
        return self.Return({"html": "<html></html>"})


class _VersionedPayload(base.BaseModel):
    __MODEL_URI__ = "tests.workflow.step.helpers.VersionedAnchor"
    a: int
    b: int


class VersionedAnchor(_VersionedPayload, StepModel):
    __VERSION__ = 0

    def execute(self):
        return self.Return({"c": self.a + self.b, "tag": "v0"})


class VersionedV1(_VersionedPayload, StepModel):
    __VERSION__ = 1

    def execute(self):
        return self.Return({"c": self.a + self.b, "tag": "v1"})


class VersionedV2(VersionedAnchor):
    __VERSION__ = 2

    def execute(self):
        return self.Return({"c": self.a + self.b, "tag": "v2"})


class ContextModel(StepModel):
    a: int

    def execute(self):
        if self.executionContext is None:
            raise RuntimeError("missing execution context")
        return self.Return({"c": self.a})


class CacheDisabledModel(StepModel):
    a: int

    frameCacheEnabled: ClassVar[bool] = False

    def execute(self):
        return self.Return({"c": self.a})
