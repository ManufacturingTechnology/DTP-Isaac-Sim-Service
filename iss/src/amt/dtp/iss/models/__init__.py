"""The shared pydantic models: the service configuration (`configuration`), workpieces and their materials
(`workpiece`), and the geometry workpieces are spawned from (`geometry`). This package is the public import path
for all of them (the Management API's routers and client, the coprocessor and the extension import from here), so
a model can move between the modules below without breaking an import. `_editing` is private: the model editor's
helpers, extension-only code that lives here to be tested (ADR-0049)."""
from .configuration import ApplicationConfiguration
from .geometry import FaceGeometry, PointGeometry
from .workpiece import MaterialProperties, WorkpieceModel

__all__ = [
    "ApplicationConfiguration",
    "FaceGeometry",
    "MaterialProperties",
    "PointGeometry",
    "WorkpieceModel",
]
