"""Behavior scripts as files: the model a prim stores to name its script (`BehaviorModel`), what tools that read
or write testbed packages need. Nothing here touches a stage: the extension's `entity/behavior.py` resolves a
prim's script path and loads the file with the private `packaging._loader.ModuleLoader`. Moved from the
extension on 2026-11-10 (the lib/extension refactor).
"""
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field


class BehaviorModel(BaseModel):
    """What a behavior prim stores (as JSON in its custom data, under `custom_data_key`): the path of its script,
    absolute or relative to the USD file the prim comes from. A script's configuration is stored separately, under
    `config_custom_data_key`, in the shape of the script's own config model."""

    model_config = ConfigDict(validate_assignment=True)
    model_name: ClassVar[str] = "Behavior"
    custom_data_key: ClassVar[str] = "amt:dtp:behavior:data"
    config_custom_data_key: ClassVar[str] = "amt:dtp:behavior:config"

    script_path: Path = Field(
        title="Script Path",
        description="The path to the script file.",
        json_schema_extra={
            "extensions": [".py"],
        },
    )
