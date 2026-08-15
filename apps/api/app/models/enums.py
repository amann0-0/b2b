"""Shared enumerations for DataQualify."""
from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    PLATFORM_OWNER = "platform_owner"
    ORG_ADMIN = "org_admin"
    PROJECT_MANAGER = "project_manager"
    DATA_ANALYST = "data_analyst"
    REVIEWER = "reviewer"
    VIEWER = "viewer"


class ProjectStatus(StrEnum):
    DRAFT = "DRAFT"
    READY = "READY"
    PROCESSING = "PROCESSING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    ARCHIVED = "ARCHIVED"


class DatasetStatus(StrEnum):
    UPLOADING = "UPLOADING"
    UPLOADED = "UPLOADED"
    VALIDATING = "VALIDATING"
    READY = "READY"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class RecordStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSED = "PROCESSED"
    ERROR = "ERROR"
    SKIPPED = "SKIPPED"


class Decision(StrEnum):
    QUALIFIED = "QUALIFIED"
    REJECTED = "REJECTED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    PENDING = "PENDING"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EDITED = "EDITED"
    ESCALATED = "ESCALATED"


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    PARTIAL = "PARTIAL"


class JobType(StrEnum):
    IMPORT = "IMPORT"
    PROCESS = "PROCESS"
    EXPORT = "EXPORT"


class BusinessType(StrEnum):
    BUSINESS = "business"
    NONPROFIT = "nonprofit"
    GOVERNMENT = "government"
    EDUCATIONAL = "educational"
    PERSONAL = "personal"
    BLOG_MEDIA = "blog_media"
    MARKETPLACE = "marketplace"
    DIRECTORY = "directory"
    PARKED_DOMAIN = "parked_domain"
    INACTIVE = "inactive"
    UNKNOWN = "unknown"


class PaidStatus(StrEnum):
    PAID_CONFIRMED = "PAID_CONFIRMED"
    PAID_LIKELY = "PAID_LIKELY"
    FREEMIUM = "FREEMIUM"
    FREE = "FREE"
    UNKNOWN = "UNKNOWN"


class RiskLevel(StrEnum):
    LOW_RISK = "LOW_RISK"
    MEDIUM_RISK = "MEDIUM_RISK"
    HIGH_RISK = "HIGH_RISK"
    UNKNOWN = "UNKNOWN"


class WebsiteStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    INVALID = "INVALID"
    UNKNOWN = "UNKNOWN"


class ExportStatus(StrEnum):
    QUEUED = "QUEUED"
    GENERATING = "GENERATING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class OrgPlan(StrEnum):
    FREE = "FREE"
    STARTER = "STARTER"
    BUSINESS = "BUSINESS"
    ENTERPRISE = "ENTERPRISE"


class SubscriptionStatus(StrEnum):
    TRIALING = "TRIALING"
    ACTIVE = "ACTIVE"
    PAST_DUE = "PAST_DUE"
    CANCELED = "CANCELED"
