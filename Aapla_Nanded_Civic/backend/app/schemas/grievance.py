from typing import Literal
from pydantic import BaseModel, Field


class AiIntakeRequest(BaseModel):
    category_id: str | None = Field(None, max_length=32)
    policy_version: int | None = None
    answers: dict = Field(default_factory=dict)
    allow_hosted_ai: bool = False
    reported_severity: Literal["unknown","minor","disruption","hazard"] = "unknown"
    affected_people_estimate: int | None = Field(None,ge=1,le=1000000)
    text: str = Field(..., min_length=3, max_length=4000)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    ward: str | None = Field(None,max_length=100)
    is_sensitive: bool = False


class GrievanceCreateRequest(BaseModel):
    category_id: str | None = Field(None, max_length=32)
    policy_version: int | None = None
    answers: dict = Field(default_factory=dict)
    allow_hosted_ai: bool = False
    reported_severity: Literal["unknown","minor","disruption","hazard"] = "unknown"
    affected_people_estimate: int | None = Field(None,ge=1,le=1000000)
    submission_key: str | None = Field(None, pattern=r"^[a-zA-Z0-9_-]{16,80}$")
    consent_version: Literal["1"]
    document_id: str | None = Field(None, max_length=512)
    title: str = Field(..., min_length=3, max_length=300)
    original_text: str = Field(..., min_length=3, max_length=4000)
    language: Literal["mr", "hi", "en", "English", "Marathi", "Hindi"] = "en"
    category: str = Field("Solid Waste Management",max_length=120)
    department: str = Field("Sanitation & Solid Waste",max_length=200)
    priority: str = "Medium"
    sla_hours: int = 48
    ward: str | None = Field(None, max_length=100)
    address: str = Field("Nanded, Maharashtra",max_length=300)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    before_photo: str | None = Field(None, max_length=4_000_030)
    is_sensitive: bool = False
    confidence: float = 0.92
    ai_reason: str | None = None
    linked_incident_id: str | None = None
    duplicate_of_id: str | None = None


class OfficerOverrideRequest(BaseModel):
    department: str
    priority: Literal["Critical", "High", "Medium", "Low"]
    reason: str = Field("Officer domain review",max_length=1000)


class WorkOrderAssignRequest(BaseModel):
    worker_id: int
    instructions: str = Field(..., min_length=3,max_length=2000)


class WorkerCompletionRequest(BaseModel):
    after_photo: str | None = Field(None, max_length=4_000_030)
    remarks: str = Field(..., min_length=3,max_length=2000)


class OfficerVerifyRequest(BaseModel):
    approved: bool
    note: str = Field("",max_length=1000)


class CitizenConfirmRequest(BaseModel):
    resolved: bool
    rating: int = Field(default=5, ge=1, le=5)
    comment: str = Field("",max_length=1000)


class RoutineResolutionRequest(BaseModel):
    after_photo: str = Field(...,min_length=24,max_length=4_000_030)
    note: str = Field(...,min_length=12,max_length=1000)
    attested: Literal[True]
