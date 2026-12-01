from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

_NODULE_EXAMPLE = {
    "size_cm": 1.4,
    "location": "right upper lobe",
    "type": "solid",
    "margins": "smooth",
    "confidence": 0.92,
}

_NODULES_EXAMPLE = [
    _NODULE_EXAMPLE,
    {
        "size_cm": 0.6,
        "location": "right upper lobe",
        "type": "ground-glass",
        "margins": "lobulated",
        "confidence": 0.74,
    },
]


class NoduleInput(BaseModel):
    """One nodule seen on a slice. Stored as JSON.

    The fields below are the ones with a known meaning and type. Any other key is
    accepted and stored as sent, so the agent can report more without a schema
    change.
    """

    model_config = ConfigDict(extra="allow", json_schema_extra={"example": _NODULE_EXAMPLE})

    size_cm: Optional[float] = Field(None, ge=0, description="Size in centimetres.")
    location: Optional[str] = Field(
        None, description="Anatomical location, e.g. 'right upper lobe'."
    )
    type: Optional[str] = Field(
        None, description="Nodule type, e.g. 'solid', 'part-solid' or 'ground-glass'."
    )
    margins: Optional[str] = Field(
        None, description="Margin appearance, e.g. 'smooth', 'lobulated' or 'spiculated'."
    )
    confidence: Optional[float] = Field(
        None, ge=0, le=1, description="Agent's confidence in this finding, from 0 to 1."
    )


class ImagingSliceInput(BaseModel):
    """One imaging slice. Field names match the ImagingSlice columns."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "file_id": "f_01HQ8X2K9Z_slice_12",
                "summary": "Two nodules in the right upper lobe.",
                "nodule": _NODULES_EXAMPLE,
            }
        },
    )

    file_id: str = Field(..., description="filenest's opaque id for this slice's file.")
    summary: Optional[str] = Field(None, description="Agent-written summary of the slice.")
    nodule: Optional[List[NoduleInput]] = Field(
        None,
        description=(
            "The nodules on this slice, one object each. Extra keys beyond the "
            "listed ones are allowed."
        ),
    )
