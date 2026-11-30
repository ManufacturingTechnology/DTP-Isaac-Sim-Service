"""The service configuration (`ApplicationConfiguration`): what the extension reads at start and the Management API
serves and edits. Split out of `models/__init__.py` on 2026-11-10."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


# --8<-- [start:ApplicationConfiguration]
class ApplicationConfiguration(BaseModel):
    environments_directory_path: Optional[str] = Field(
        None,
        title="Environments Directory Path",
        description="Path to directory where environments are stored",
    )
    assets_directory_path: Optional[str] = Field(
        None,
        title="Assets Directory Path",
        description="Path to directory where assets are stored",
    )
    particle_diameter: Optional[float] = Field(
        None,
        title="Particle Diameter",
        description="The global diameter of particles in particle workpieces in meters",
    )
    maximum_edge_length: Optional[float] = Field(
        None,
        title="Maximum Edge Length",
        description="The global maximum length of face workpiece edges in meters",
    )
    autostart_coprocessor: Optional[bool] = Field(
        None,
        title="Autostart CoProcessor",
        description="Whether the coprocessor should be automatically started with the ISE.",
    )
    log_level: Optional[Literal["trace", "debug", "info", "warning", "error", "critical"]] = Field(
        None,
        title="Log Level",
        description="The log level",
    )
    hide_waypoints_on_play: Optional[bool] = Field(
        None,
        title="Hide Waypoints on Play",
        description="Whether waypoints should be automatically hidden on play and automatically shown on stop."
    )
    debug_draw_enabled: Optional[bool] = Field(
        None,
        title="Debug Draw Enabled",
        description="Whether debug draw lines and points should be shown",
    )
    kinematics_service_port: Optional[int] = Field(
        None,
        ge=1,
        le=65535,
        title="Kinematics Service Port",
        description="The TCP port of the kinematics service (robot kinematics over a REST API; read when the extension starts).",
    )
# --8<-- [end:ApplicationConfiguration]

# --8<-- [start:ApplicationConfigurationDefault]
    @staticmethod
    def get_default_configuration() -> "ApplicationConfiguration":
        return ApplicationConfiguration(
            environments_directory_path="environments",
            assets_directory_path="assets",
            particle_diameter=0.0254, # one inch
            maximum_edge_length=0.0254, # one inch
            autostart_coprocessor=True,
            log_level="warning",
            hide_waypoints_on_play=False,
            debug_draw_enabled=True,
            kinematics_service_port=8014,
        )
# --8<-- [end:ApplicationConfigurationDefault]
