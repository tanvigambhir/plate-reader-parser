"""The schema: what a valid well and a valid plate look like."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Well(BaseModel):
    """One reading: one well at one wavelength."""

    well: str = Field(pattern=r"^[A-H](1[0-2]|[1-9])$")
    row: str
    column: int
    wavelength_nm: int = Field(gt=0)
    value: float | None = Field(ge=0, allow_inf_nan=False)
    units: Literal["OD"]
    flag: Literal["ok", "overflow", "missing"]
    well_type: Literal["sample", "blank", "standard"]
    sample_id: str = Field(min_length=1)
    concentration_ug_per_ml: float | None = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_fields_agree(self):
        """Rules that involve two fields at once."""
        if (self.flag == "ok") != (self.value is not None):
            raise ValueError("a well has a value only when its flag is 'ok'")
        if self.well_type == "standard" and self.concentration_ug_per_ml is None:
            raise ValueError("a standard must have a concentration")
        return self


class Provenance(BaseModel):
    """Where the data came from."""

    source_file: str
    sha256: str
    parser_version: str
    parsed_at: datetime


class Plate(BaseModel):
    """A whole plate: metadata, readings and provenance."""

    # The plate ID becomes a file name, so only safe characters are allowed.
    plate_id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    instrument: str = Field(min_length=1)
    operator: str = Field(min_length=1)
    read_date: datetime
    wavelengths_nm: list[int]
    wells: list[Well]
    provenance: Provenance
