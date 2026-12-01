from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class PlainNoduleResponse(BaseModel):
    """Only the keys that were stored come back, including any extra ones."""

    model_config = ConfigDict(extra="allow")

    size_cm: Optional[float] = Field(None, description="Size in centimetres.")
    location: Optional[str] = None
    type: Optional[str] = None
    margins: Optional[str] = None
    confidence: Optional[float] = Field(None, description="From 0 to 1.")


class PlainImagingSliceResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int = Field(..., description="Id of the imaging slice.")
    file_id: str = Field(..., description="filenest's opaque id for this slice's file.")
    summary: Optional[str] = None
    nodule: Optional[List[PlainNoduleResponse]] = None
