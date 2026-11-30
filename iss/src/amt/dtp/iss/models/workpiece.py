"""Workpieces: the material a workpiece is made of (`MaterialProperties`, every kind: rigid, deformable, particle,
and the visual properties) and what a workpiece prim stores in its custom data (`WorkpieceModel`). Split out of
`models/__init__.py` on 2026-11-10."""
from typing import ClassVar, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field


# --8<-- [start:MaterialProperties]
class MaterialProperties(BaseModel):
    # Global
    density: float = Field(
        1_000.0, # Water
        description="The global density in kg/m^3."
    )
    friction: float = Field(
        0.001,
        description="The global friction coefficient (unitless)."
    )

    # Rigid Workpiece
    rigid_density: Optional[float] = Field(
        None,
        description="The density when a rigid workpiece in kg/m^3. " \
        "This overrides the global density."
    )
    rigid_static_friction: Optional[float] = Field(
        None,
        description="The static friction coefficient when a rigid workpiece (unitless). " \
        "This overrides the global friction coefficient."
    )
    rigid_dynamic_friction: Optional[float] = Field(
        None,
        description="The dynamic friction coefficient when a rigid workpiece (unitless). " \
        "This overrides the global friction coefficient."
    )
    rigid_restitution: float = Field(
        0.0,
        description="(unitless)"
    )
    #damping: float = 0.0

    # Deformable Workpiece
    deformable_density: Optional[float] = Field(
        None,
        description="The density when a rigid workpiece in kg/m^3. " \
        "This overrides the global density."
    )
    deformable_static_friction: Optional[float] = Field(
        None,
        description="The static friction coefficient when a rigid workpiece (unitless). " \
        "This overrides the global friction coefficient."
    )
    deformable_dynamic_friction: Optional[float] = Field(
        None,
        description="The dynamic friction coefficient when a rigid workpiece (unitless). " \
        "This overrides the global friction coefficient."
    )
    deformable_youngs_modulus: float = Field(
        1e6,
        description="(Pa)"
    )
    deformable_poissons_ratio: float = Field(
        0.49, # unitless, 0.0 to 0.5
        description=""
    )
    deformable_elasticity_damping: float = Field(
        0.05, # unitless
        description=""
    )

    # Particle Workpiece
    particle_density: Optional[float] = Field(
        None,
        description="The density when a rigid workpiece in kg/m^3. " \
        "This overrides the global density."
    )
    particle_friction: Optional[float] = Field(
        None,
        description="The friction coefficient when a rigid workpiece (unitless). " \
        "This overrides the global friction coefficient."
    )
    particle_fluid: bool = Field(
        True,
        description="Whether the material is a fluid [true] or non-fluid [false] (e.g., sand)."
    )
    particle_viscosity: float = Field(
        8.0,
        description=""
    )
    particle_cohesion: float = Field(
        0.0,
        description=""
    )
    particle_surface_tension: float = Field(
        0.004,
        description=""
    )
    particle_damping: float = Field(
        0.003,
        description=""
    )

    # Visual Properties
    visual_color: Tuple[float, float, float] = Field(
        (0.15, 0.15, 0.15), # Isaac default is (0.2, 0.2, 0.2), use slightly different to differentiate
        description="The RGB color values from 0.0 to 1.0"
    )
    visual_roughness: float = Field(
        0.5, # 0.0 to 1.0
        description=""
    )
    # Visual Properties Solid Only
    visual_solid_metallic_constant: float = Field(
        0.0, # 0.0 to 1.0
        description=""
    )
    # Visual Properties Glass Only
    visual_glass: bool = Field(
        False,
        description="Whether the material is glass [true] or normal/opaque [false]."
    )
    visual_glass_index_of_refraction: float = Field(
        1.491, # 0.0 to 4.0
        description=""
    )
    visual_glass_volume_absorption_scale: float = Field(
        0.001, # 0.0 to 1.0
        description=""
    )
    visual_glass_thin_walled: bool = Field(
        False,
        description=""
    )
# --8<-- [end:MaterialProperties]


class WorkpieceModel(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    model_name: ClassVar[str] = "Workpiece"
    custom_data_key: ClassVar[str] = "amt:dtp:workpiece:data"

    id: str = Field(
        #None,
        title="ID",
        description="A unique identifier of a workpiece instance. None if the workpiece hasn't been defined yet.",
    )
    kind_id: Optional[str] = Field(
        None,
        title="Part Kind ID",
        description="A unique identifier for the type of workpiece.",
    )
    state_id: Optional[str] = Field(
        None,
        title="Part State ID",
        description="The state of the workpiece, such as 'raw', 'finished', or 'op20'.",
    )
