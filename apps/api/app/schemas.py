"""Pydantic request/response schemas for the API."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, EmailStr, Field


# ---------- Auth ----------
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=1)
    organization_name: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RequestPasswordReset(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    password: str = Field(min_length=8)


class VerifyEmailRequest(BaseModel):
    token: str


class UserOut(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    is_email_verified: bool
    is_platform_owner: bool


# ---------- Organizations ----------
class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1)


class OrganizationOut(BaseModel):
    id: str
    name: str
    slug: str
    plan: str
    role: str


class MemberAdd(BaseModel):
    user_id: str
    role: str


class MemberRoleUpdate(BaseModel):
    role: str


class MemberOut(BaseModel):
    id: str
    user_id: str
    email: str
    full_name: str
    role: str
    created_at: str


# ---------- Projects ----------
class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    client_name: str | None = None
    project_type: str = "general"
    input_schema: dict[str, Any] = {}
    output_schema: dict[str, Any] = {}
    processing_rules: dict[str, Any] = {}
    exclusion_rules: dict[str, Any] = {}
    validation_rules: dict[str, Any] = {}
    enrichment_settings: dict[str, Any] = {}
    ai_settings: dict[str, Any] = {"enabled": True}
    status: str = "DRAFT"


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    description: str | None = None
    client_name: str | None = None
    project_type: str | None = None
    input_schema: dict[str, Any] | None = None
    output_schema: dict[str, Any] | None = None
    processing_rules: dict[str, Any] | None = None
    exclusion_rules: dict[str, Any] | None = None
    validation_rules: dict[str, Any] | None = None
    enrichment_settings: dict[str, Any] | None = None
    ai_settings: dict[str, Any] | None = None
    status: str | None = None


class ProjectOut(BaseModel):
    id: str
    organization_id: str
    name: str
    description: str | None
    client_name: str | None
    project_type: str
    status: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    processing_rules: dict[str, Any]
    exclusion_rules: dict[str, Any]
    validation_rules: dict[str, Any]
    enrichment_settings: dict[str, Any]
    ai_settings: dict[str, Any]
    created_at: str
    updated_at: str


# ---------- Rules ----------
class RuleCreate(BaseModel):
    name: str = Field(min_length=1)
    description: str | None = None
    rule_json: dict[str, Any]


class RuleUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    rule_json: dict[str, Any] | None = None
    is_active: bool | None = None


class RuleOut(BaseModel):
    id: str
    project_id: str
    name: str
    description: str | None
    rule_json: dict[str, Any]
    version: int
    is_active: bool
    created_at: str


# ---------- Datasets ----------
class DatasetCreate(BaseModel):
    name: str = Field(min_length=1)
    project_id: str


class DatasetOut(BaseModel):
    id: str
    project_id: str
    name: str
    filename: str
    file_format: str
    size_bytes: int
    row_count: int
    columns: list[dict[str, Any]]
    column_mappings: dict[str, Any]
    status: str
    error_message: str | None
    created_at: str


class ImportJobResponse(BaseModel):
    job_id: str
    status: str


# ---------- Records ----------
class RecordQueryResponse(BaseModel):
    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int
    pages: int


class DecisionSummary(BaseModel):
    total: int
    processed: int
    qualified: int
    rejected: int
    review: int
    error: int


# ---------- Jobs ----------
class JobOut(BaseModel):
    id: str
    project_id: str
    dataset_id: str | None
    job_type: str
    status: str
    progress_percent: float
    total_rows: int
    processed_rows: int
    qualified_count: int
    rejected_count: int
    review_count: int
    error_count: int
    error_message: str | None
    created_at: str | None
    started_at: str | None
    completed_at: str | None


class StartProcessingRequest(BaseModel):
    dataset_id: str


# ---------- Reviews ----------
class ReviewAction(BaseModel):
    action: str
    note: str | None = None
    edited_data: dict[str, Any] | None = None


class ReviewOut(BaseModel):
    id: str
    record_id: str
    status: str
    original_decision: str
    final_decision: str | None
    review_note: str | None
    created_at: str | None
    record: dict[str, Any]


# ---------- Exports ----------
class ExportCreate(BaseModel):
    dataset_id: str
    file_format: str
    filters: dict[str, Any] = {}


class ExportOut(BaseModel):
    id: str
    project_id: str
    dataset_id: str | None
    file_format: str
    status: str
    row_count: int
    filters: dict[str, Any]
    completed_at: str | None
    error_message: str | None
    download_url: str | None = None
    created_at: str | None


# ---------- API keys ----------
class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1)
    scopes: list[str] = []


class ApiKeyOut(BaseModel):
    id: str
    name: str
    key_prefix: str
    scopes: list[str]
    is_active: bool
    created_at: str
    last_used_at: str | None


class ApiKeyCreated(ApiKeyOut):
    full_key: str


# ---------- Webhooks ----------
class WebhookCreate(BaseModel):
    name: str = Field(min_length=1)
    url: str
    events: list[str]


class WebhookUpdate(BaseModel):
    name: str | None = None
    url: str | None = None
    events: list[str] | None = None
    is_active: bool | None = None


class WebhookOut(BaseModel):
    id: str
    name: str
    url: str
    events: list[str]
    is_active: bool
    created_at: str


# ---------- Usage ----------
class UsageOut(BaseModel):
    records_processed: int
    ai_cost_usd: float
    exports: int
    by_type: dict[str, float]


class PlanOut(BaseModel):
    plan: str
    limits: dict[str, Any]
    status: str
    provider: str


# ---------- Audit ----------
class AuditLogOut(BaseModel):
    id: str
    action: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    created_at: str
