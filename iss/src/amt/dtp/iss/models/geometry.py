"""The geometry a workpiece is spawned from, as the Management API and the coprocessor exchange it: a mesh
(`FaceGeometry`) or particles (`PointGeometry`). The generators and transformers that produce them are the
`amt.dtp.iss.geometry` domain. Split out of `models/__init__.py` on 2026-11-10."""
from typing import List, Optional

from pydantic import BaseModel, Field


class FaceGeometry(BaseModel):
    vertices: List[List[float]] = Field(
        description="An array of position vectors representing the position of every vertex in the object",
    )
    faces: List[List[int]] = Field(
        description="An array of connections which represent the indexes of vertexes which form a face."
    )
    normals: Optional[List[List[float]]] = Field(
        default=None,
        description="An array of vectors which represent the normal direction of faces at each vertex."
    )


class PointGeometry(BaseModel):
    diameter: float = Field(
        description="The diameter of every particle in the object.",
    )
    positions: List[List[float]] = Field(
        description="An array of position vectors representing the position of every particle in the object.",
    )
    velocities: Optional[List[List[float]]] = Field(
        default=None,
        description="An array of velocity vectors representing the velocity of every particle in the object.",
    )
