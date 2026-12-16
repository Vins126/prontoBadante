"""The scoring rubric: a CONTRACT shared by the judge prompt, the decision model and the UI.

Hard filters exclude a caregiver; soft criteria are scored 1-5 and weighted.
Forbidden criteria (nationality, religion, ethnicity) do not exist here by design.
"""

from dataclasses import dataclass
from enum import StrEnum


class HardFilter(StrEnum):
    STATUS_ACTIVE = "status_active"
    WITHIN_DISTANCE = "within_distance"  # distance <= caregiver.max_distance_km
    CARE_TYPE = "care_type"  # live-in / night must match; day and hourly are interchangeable
    SCHEDULE_OVERLAP = "schedule_overlap"  # weekdays and hours covered
    PERIOD = "period"  # available for the requested dates and duration
    PETS = "pets"  # pets at home -> caregiver ok_with_pets
    SMOKING = "smoking"  # smoker only if recipient smoking_ok
    DRIVER = "driver"  # needs_driver -> license + car
    CONDITION_SKILLS = "condition_skills"  # e.g. cognitive_support need -> dementia skill


class SoftCriterion(StrEnum):
    SKILLS_FIT = "skills_fit"
    EXPERIENCE = "experience"
    LANGUAGE = "language"
    HABITS = "habits"  # cooking, diet
    RELIGIOUS_RESPECT = "religious_respect"  # respects the recipient's practices
    INTIMATE_CARE_PREFERENCE = "intimate_care_preference"
    PROXIMITY = "proximity"  # computed by code from distance, not by the LLM
    QUALIFICATIONS = "qualifications"  # computed by code from verified qualifications


LLM_SCORED: frozenset[SoftCriterion] = frozenset(
    {
        SoftCriterion.SKILLS_FIT,
        SoftCriterion.EXPERIENCE,
        SoftCriterion.LANGUAGE,
        SoftCriterion.HABITS,
        SoftCriterion.RELIGIOUS_RESPECT,
    }
)
CODE_SCORED: frozenset[SoftCriterion] = frozenset(set(SoftCriterion) - LLM_SCORED)


@dataclass(frozen=True)
class RubricLevel:
    score: int
    meaning_it: str


RUBRIC: dict[SoftCriterion, tuple[RubricLevel, ...]] = {
    SoftCriterion.SKILLS_FIT: (
        RubricLevel(1, "Non copre la maggior parte dei bisogni"),
        RubricLevel(3, "Copre i bisogni principali, con lacune"),
        RubricLevel(5, "Copre tutti i bisogni dichiarati"),
    ),
    SoftCriterion.EXPERIENCE: (
        RubricLevel(1, "Nessuna esperienza con situazioni simili"),
        RubricLevel(3, "Qualche anno con situazioni simili"),
        RubricLevel(5, "Esperienza lunga e specifica con la stessa condizione"),
    ),
    SoftCriterion.LANGUAGE: (
        RubricLevel(1, "Nessuna lingua in comune a livello utile"),
        RubricLevel(3, "Lingua in comune a livello intermedio"),
        RubricLevel(5, "Lingua dell'assistito fluente o madrelingua"),
    ),
    SoftCriterion.HABITS: (
        RubricLevel(1, "Abitudini alimentari e di cucina incompatibili"),
        RubricLevel(3, "Compatibili con qualche adattamento"),
        RubricLevel(5, "Pienamente compatibili"),
    ),
    SoftCriterion.RELIGIOUS_RESPECT: (
        RubricLevel(1, "Nulla indica che possa rispettare le pratiche richieste"),
        RubricLevel(3, "Neutrale o non pertinente"),
        RubricLevel(5, "Indica esplicitamente di poterle rispettare e sostenere"),
    ),
}

DEFAULT_WEIGHTS: dict[SoftCriterion, float] = {
    SoftCriterion.SKILLS_FIT: 0.25,
    SoftCriterion.EXPERIENCE: 0.15,
    SoftCriterion.LANGUAGE: 0.15,
    SoftCriterion.HABITS: 0.10,
    SoftCriterion.RELIGIOUS_RESPECT: 0.05,
    SoftCriterion.INTIMATE_CARE_PREFERENCE: 0.05,
    SoftCriterion.PROXIMITY: 0.15,
    SoftCriterion.QUALIFICATIONS: 0.10,
}

TOP_K = 3
MIN_SCORE, MAX_SCORE = 1, 5
