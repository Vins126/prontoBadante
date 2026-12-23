"""Closed vocabularies shared by the database, the API and the matching pipeline.

These enums are a CONTRACT: changing them needs a dedicated issue and a migration.

Deliberately absent: nationality, religion, ethnicity (art. 10 D.Lgs. 276/2003).
A test (tests/test_forbidden_fields.py) fails if they appear anywhere in the schema.
"""

from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    OPERATOR = "operator"
    CAREGIVER = "caregiver"


class CaregiverStatus(StrEnum):
    CANDIDATE = "candidate"  # applied, waiting for operator review
    ACTIVE = "active"  # verified, can be matched
    BUSY = "busy"  # currently placed with a family
    SUSPENDED = "suspended"
    REJECTED = "rejected"


class Gender(StrEnum):
    """Only used as a preference for intimate care, never as a hard filter."""

    FEMALE = "female"
    MALE = "male"
    OTHER = "other"


class LanguageLevel(StrEnum):
    BASIC = "basic"
    INTERMEDIATE = "intermediate"
    FLUENT = "fluent"
    NATIVE = "native"


class QualificationType(StrEnum):
    REGIONAL_FAMILY_ASSISTANT = (
        "regional_family_assistant"  # attestato regionale assistente familiare
    )
    OSS = "oss"  # operatore socio-sanitario
    REGIONAL_REGISTER = "regional_register"
    MUNICIPAL_REGISTER = "municipal_register"
    UNI_11766 = "uni_11766"
    FIRST_AID = "first_aid"
    OTHER = "other"


class SkillKind(StrEnum):
    ACTIVITY = "activity"
    CONDITION = "condition"


class Skill(StrEnum):
    """Activity areas from the national guidelines (D.I. 19/09/2025) + care conditions."""

    # activity areas
    PERSONAL_CARE = "personal_care"  # igiene e cura della persona
    MOBILITY = "mobility"  # mobilizzazione e trasferimenti
    NUTRITION = "nutrition"  # alimentazione e preparazione pasti
    HOUSEHOLD = "household"  # cura della casa
    SUPERVISION = "supervision"  # sorveglianza, anche notturna
    COMPANIONSHIP = "companionship"  # relazione e compagnia
    ACCOMPANIMENT = "accompaniment"  # accompagnamento (visite, commissioni)
    # conditions
    DEMENTIA = "dementia"  # demenza / Alzheimer
    PARKINSON = "parkinson"
    BEDRIDDEN = "bedridden"  # persona allettata
    POST_STROKE = "post_stroke"
    DISABILITY = "disability"
    END_OF_LIFE = "end_of_life"

    @property
    def kind(self) -> SkillKind:
        return SkillKind.CONDITION if self in _CONDITIONS else SkillKind.ACTIVITY


_CONDITIONS = {
    Skill.DEMENTIA,
    Skill.PARKINSON,
    Skill.BEDRIDDEN,
    Skill.POST_STROKE,
    Skill.DISABILITY,
    Skill.END_OF_LIFE,
}


class CcnlLevel(StrEnum):
    """Indicative level of the domestic work national contract (CCNL lavoro domestico)."""

    CS = "CS"  # assistenza a persone autosufficienti
    DS = "DS"  # assistenza a persone non autosufficienti, con formazione


class AvailabilityType(StrEnum):
    LIVE_IN = "live_in"  # convivenza
    DAY = "day"
    NIGHT = "night"
    HOURLY = "hourly"


class FunctionalNeed(StrEnum):
    """Needs, not diagnoses (data minimisation)."""

    PERSONAL_HYGIENE = "personal_hygiene"
    DRESSING = "dressing"
    TRANSFERS = "transfers"  # letto/sedia, sollevamento
    WALKING_SUPPORT = "walking_support"
    FEEDING = "feeding"
    MEDICATION_REMINDERS = "medication_reminders"
    NIGHT_SUPERVISION = "night_supervision"
    COGNITIVE_SUPPORT = "cognitive_support"  # disorientamento, memoria
    HOUSEHOLD = "household"
    COOKING = "cooking"
    SHOPPING_ERRANDS = "shopping_errands"
    ACCOMPANIMENT = "accompaniment"
    COMPANIONSHIP = "companionship"


class Diet(StrEnum):
    VEGETARIAN = "vegetarian"
    VEGAN = "vegan"
    NO_PORK = "no_pork"
    HALAL = "halal"
    KOSHER = "kosher"
    GLUTEN_FREE = "gluten_free"
    DIABETIC = "diabetic"
    LOW_SALT = "low_salt"
    SOFT_FOOD = "soft_food"


class Relationship(StrEnum):
    SELF = "self"
    CHILD = "child"
    SPOUSE = "spouse"
    RELATIVE = "relative"
    FRIEND = "friend"
    SOCIAL_WORKER = "social_worker"
    OTHER = "other"


class RequestStatus(StrEnum):
    """See docs/diagrams/states.md."""

    SUBMITTED = "submitted"  # form sent, consent declared
    IN_REVIEW = "in_review"  # operator confirmed consent at first contact
    MATCHING = "matching"  # a match run is in progress
    PROPOSED = "proposed"  # top 3 ready, operator deciding
    OUTCOME_SENT = "outcome_sent"  # operator sent the proposal to the family
    PLACED = "placed"  # family accepted
    CLOSED = "closed"  # declined, withdrawn or finished
    CANCELLED = "cancelled"


class ReplacementType(StrEnum):
    """Why a request replaces another one (#108)."""

    TEMPORARY = "temporary"  # the first caregiver comes back
    PERMANENT = "permanent"


class CloseReason(StrEnum):
    """Why a request was cancelled or closed early. Written in `audit_logs`, never free text."""

    NO_LONGER_NEEDED = "no_longer_needed"
    FOUND_ELSEWHERE = "found_elsewhere"
    CONSENT_WITHDRAWN = "consent_withdrawn"  # art. 7(3) GDPR
    NO_SUITABLE_CAREGIVER = "no_suitable_caregiver"
    FAMILY_UNREACHABLE = "family_unreachable"
    DUPLICATE = "duplicate"


class MatchStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ContactChannel(StrEnum):
    EMAIL = "email"
    PHONE = "phone"
    OTHER = "other"


class MatchOutcome(StrEnum):
    ACCEPTED = "accepted"
    DECLINED = "declined"
    NO_ANSWER = "no_answer"


class FollowUpStatus(StrEnum):
    """Check on the relationship 30 days after placement."""

    GOING_WELL = "going_well"
    ISSUES = "issues"
    ENDED = "ended"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class LlmPurpose(StrEnum):
    EXTRACT = "extract"
    JUDGE = "judge"
    EXPLAIN = "explain"
    EVAL_JUDGE = "eval_judge"
