import enum


class VerificationStatus(str, enum.Enum):
    VERIFIED = "VERIFIED"
    SELF_REPORTED = "SELF_REPORTED"
    PARSED_PENDING_REVIEW = "PARSED_PENDING_REVIEW"


class JobStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    DUPLICATE = "DUPLICATE"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"


class MatchClassification(str, enum.Enum):
    EXCELLENT = "EXCELLENT"      # 85-100
    STRONG = "STRONG"            # 70-84
    POTENTIAL = "POTENTIAL"      # 55-69
    LOW_PRIORITY = "LOW_PRIORITY"  # <55


class EligibilityStatus(str, enum.Enum):
    ELIGIBLE = "ELIGIBLE"
    BORDERLINE = "BORDERLINE"
    INELIGIBLE = "INELIGIBLE"


class ApplicationStatus(str, enum.Enum):
    DISCOVERED = "DISCOVERED"
    MATCHED = "MATCHED"
    PREPARED = "PREPARED"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    SUBMITTED = "SUBMITTED"
    SCREENING = "SCREENING"
    INTERVIEW = "INTERVIEW"
    OFFER = "OFFER"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class EmailDirection(str, enum.Enum):
    OUTBOUND = "OUTBOUND"
    INBOUND = "INBOUND"


class EmailStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    APPROVED = "APPROVED"
    SENT = "SENT"
    RECEIVED = "RECEIVED"
    FAILED = "FAILED"
    SUPPRESSED = "SUPPRESSED"


class FollowUpStatus(str, enum.Enum):
    SCHEDULED = "SCHEDULED"
    DRAFT_READY = "DRAFT_READY"
    SENT = "SENT"
    STOPPED = "STOPPED"
    COMPLETED = "COMPLETED"


class WorkflowStatus(str, enum.Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ApprovalType(str, enum.Enum):
    RESUME_TAILOR = "RESUME_TAILOR"
    APPLICATION_SUBMIT = "APPLICATION_SUBMIT"
    EMAIL_SEND = "EMAIL_SEND"
    FOLLOW_UP_SEND = "FOLLOW_UP_SEND"
    PROFILE_CHANGE = "PROFILE_CHANGE"


class ApprovalStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
