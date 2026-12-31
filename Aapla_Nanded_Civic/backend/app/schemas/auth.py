from datetime import date
from typing import Literal
from pydantic import BaseModel, Field


class CitizenRegisterRequest(BaseModel):
    date_of_birth: date | None = None
    consent_version: Literal["1"]
    username: str = Field(..., min_length=3, max_length=60)
    full_name: str = Field(..., min_length=2, max_length=150)
    email: str | None = Field(None,max_length=180)
    phone: str = Field(...,min_length=8,max_length=24)
    password: str = Field(..., min_length=10, max_length=128)
    ward: str = Field("Ward 4 — Shivaji Nagar",max_length=100)
    language: Literal["mr", "hi", "en"] = "mr"


class PasswordLoginRequest(BaseModel):
    date_of_birth: date | None = None
    identifier: str = Field(..., min_length=1,max_length=180,description="Username, User ID (user_code), Email, or Phone")
    password: str = Field(..., min_length=4, max_length=128)
    invitation_code: str | None = Field(None,max_length=100)
    expected_role: str | None = None


class OtpSendRequest(BaseModel):
    phone: str = Field(..., min_length=8, max_length=24)
    expected_role: str | None = None
    purpose: str = "login"


class OtpVerifyRequest(BaseModel):
    phone: str = Field(..., min_length=8, max_length=24)
    otp: str = Field(..., min_length=4, max_length=8)
    expected_role: str | None = None
    username: str | None = None
    full_name: str | None = None
    email: str | None = Field(None,max_length=180)
    ward: str | None = None
    language: Literal["mr", "hi", "en"] = "mr"


class DigiLockerCallbackRequest(BaseModel):
    code: str = Field(..., max_length=512)
    state: str = Field(..., max_length=128)


class StaffProvisionRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=60)
    full_name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(...,min_length=3,max_length=180)
    phone: str = Field(...,min_length=8,max_length=24)
    password: str | None = Field(None, min_length=12,max_length=128)
    jurisdiction: str | None = Field(None,max_length=150)
    approval_reference: str | None = Field(None,max_length=160)
    can_review_sensitive: bool = False
    role: str = Field(..., pattern="^(officer|worker)$")
    department_name: str = Field(...,min_length=1,max_length=200)
    ward: str = Field("Zone A — Central Nanded",max_length=100)


class OtpChallengeRequest(BaseModel):
    challenge_id: str = Field(..., max_length=64)
    otp: str = Field(..., pattern=r"^\d{6}$")

class PhoneRegisterRequest(BaseModel):
    date_of_birth: date | None = None
    consent_version: Literal["1"]
    username: str = Field(..., min_length=3, max_length=60)
    full_name: str = Field(..., min_length=2, max_length=150)
    email: str | None = Field(None,max_length=180)
    phone: str = Field(...,min_length=8,max_length=24)
    ward: str = Field(..., max_length=100)
    language: Literal["mr","hi","en"] = "mr"

class StaffReinviteRequest(BaseModel):
    jurisdiction: str = Field(...,min_length=1,max_length=150)
    approval_reference: str = Field(...,min_length=1,max_length=160)
    can_review_sensitive: bool = False
    department_name: str = Field(...,min_length=1,max_length=200)
