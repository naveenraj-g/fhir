"""Imaging slices — 0..* per staging record."""

from sqlalchemy import JSON, BigInteger, Column, ForeignKey, String, Text
from sqlalchemy.orm import relationship

from app.core.database import StagingBase as Base


class ImagingSlice(Base):
    __tablename__ = "imaging_slice"

    id = Column(BigInteger, primary_key=True, autoincrement=True, index=True)

    # Parent staging record — points at the internal PK, like
    # staging_observation.staging_medical_record_id.
    staging_medical_record_id = Column(
        BigInteger, ForeignKey("staging_record.id"), nullable=False, index=True
    )

    summary = Column(Text, nullable=True)
    # none_as_null: an absent nodule is SQL NULL, not the JSON literal `null`.
    nodule = Column(JSON(none_as_null=True), nullable=True)
    file_id = Column(String, nullable=False)

    staging_medical_record = relationship(
        "StagingMedicalRecordModel", back_populates="imaging_slices"
    )
