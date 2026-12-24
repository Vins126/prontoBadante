"""Italian labels for the codes that reach the matching prompts (#72).

The model only sees these labels, never the enum codes, so what it writes for the operator
(judge reasons, strengths and weaknesses) stays in plain Italian. Same wording as the web
forms. Languages are spoken languages (ISO 639-1), never nationality.
"""

from collections.abc import Iterable

from app.matching.criteria import SoftCriterion
from app.models.enums import (
    AvailabilityType,
    Diet,
    FunctionalNeed,
    LanguageLevel,
    QualificationType,
    Skill,
)

SKILL: dict[Skill, str] = {
    Skill.PERSONAL_CARE: "Igiene e cura della persona",
    Skill.MOBILITY: "Mobilizzazione e trasferimenti",
    Skill.NUTRITION: "Alimentazione e preparazione dei pasti",
    Skill.HOUSEHOLD: "Cura della casa",
    Skill.SUPERVISION: "Sorveglianza, anche notturna",
    Skill.COMPANIONSHIP: "Compagnia e relazione",
    Skill.ACCOMPANIMENT: "Accompagnamento (visite, commissioni)",
    Skill.DEMENTIA: "Demenza / Alzheimer",
    Skill.PARKINSON: "Parkinson",
    Skill.BEDRIDDEN: "Persona allettata",
    Skill.POST_STROKE: "Esiti di ictus",
    Skill.DISABILITY: "Disabilità",
    Skill.END_OF_LIFE: "Fine vita",
}

NEED: dict[FunctionalNeed, str] = {
    FunctionalNeed.PERSONAL_HYGIENE: "Igiene personale",
    FunctionalNeed.DRESSING: "Vestirsi e svestirsi",
    FunctionalNeed.TRANSFERS: "Alzarsi dal letto o dalla sedia",
    FunctionalNeed.WALKING_SUPPORT: "Camminare in sicurezza",
    FunctionalNeed.FEEDING: "Aiuto durante i pasti",
    FunctionalNeed.MEDICATION_REMINDERS: "Ricordare le medicine",
    FunctionalNeed.NIGHT_SUPERVISION: "Presenza e attenzione di notte",
    FunctionalNeed.COGNITIVE_SUPPORT: "Orientamento e memoria",
    FunctionalNeed.HOUSEHOLD: "Cura della casa",
    FunctionalNeed.COOKING: "Preparare i pasti",
    FunctionalNeed.SHOPPING_ERRANDS: "Spesa e commissioni",
    FunctionalNeed.ACCOMPANIMENT: "Accompagnamento fuori casa",
    FunctionalNeed.COMPANIONSHIP: "Compagnia e ascolto",
}

DIET: dict[Diet, str] = {
    Diet.VEGETARIAN: "Vegetariana",
    Diet.VEGAN: "Vegana",
    Diet.NO_PORK: "Senza carne di maiale",
    Diet.HALAL: "Alimentazione halal",
    Diet.KOSHER: "Alimentazione kosher",
    Diet.GLUTEN_FREE: "Senza glutine",
    Diet.DIABETIC: "Per diabete",
    Diet.LOW_SALT: "Povera di sale",
    Diet.SOFT_FOOD: "Cibi morbidi o frullati",
}

LANGUAGE_LEVEL: dict[LanguageLevel, str] = {
    LanguageLevel.BASIC: "Base",
    LanguageLevel.INTERMEDIATE: "Intermedio",
    LanguageLevel.FLUENT: "Fluente",
    LanguageLevel.NATIVE: "Madrelingua",
}

QUALIFICATION: dict[QualificationType, str] = {
    QualificationType.REGIONAL_FAMILY_ASSISTANT: "Attestato regionale assistente familiare",
    QualificationType.OSS: "OSS (Operatore Socio-Sanitario)",
    QualificationType.REGIONAL_REGISTER: "Iscrizione registro regionale",
    QualificationType.MUNICIPAL_REGISTER: "Iscrizione registro comunale",
    QualificationType.UNI_11766: "Certificazione UNI 11766",
    QualificationType.FIRST_AID: "Primo soccorso",
    QualificationType.OTHER: "Altro attestato o corso",
}

CARE_TYPE: dict[AvailabilityType, str] = {
    AvailabilityType.LIVE_IN: "Convivenza",
    AvailabilityType.DAY: "Di giorno",
    AvailabilityType.NIGHT: "Di notte",
    AvailabilityType.HOURLY: "A ore",
}

CRITERION: dict[SoftCriterion, str] = {
    SoftCriterion.SKILLS_FIT: "Competenze",
    SoftCriterion.EXPERIENCE: "Esperienza",
    SoftCriterion.LANGUAGE: "Lingua",
    SoftCriterion.HABITS: "Abitudini e cucina",
    SoftCriterion.RELIGIOUS_RESPECT: "Pratiche religiose",
    SoftCriterion.INTIMATE_CARE_PREFERENCE: "Cura intima",
    SoftCriterion.PROXIMITY: "Vicinanza",
    SoftCriterion.QUALIFICATIONS: "Qualifiche",
}

WEEKDAY = {
    1: "Lunedì",
    2: "Martedì",
    3: "Mercoledì",
    4: "Giovedì",
    5: "Venerdì",
    6: "Sabato",
    7: "Domenica",
}

# Every language the web forms offer.
LANGUAGE = {
    "ar": "Arabo",
    "bg": "Bulgaro",
    "bn": "Bengalese",
    "de": "Tedesco",
    "el": "Greco",
    "en": "Inglese",
    "es": "Spagnolo",
    "fr": "Francese",
    "hi": "Hindi",
    "hr": "Croato",
    "hu": "Ungherese",
    "it": "Italiano",
    "ka": "Georgiano",
    "pl": "Polacco",
    "pt": "Portoghese",
    "ro": "Romeno",
    "ru": "Russo",
    "sq": "Albanese",
    "sr": "Serbo",
    "tl": "Filippino (Tagalog)",
    "uk": "Ucraino",
    "ur": "Urdu",
    "zh": "Cinese",
}


def language(code: str) -> str:
    """Italian name of a spoken language; an unknown code is passed through as it is."""
    return LANGUAGE.get(code, code)


def judgement(score: int) -> str:
    """A 1-5 score in one word, for prompts that must not read or repeat numbers."""
    return {1: "basso", 2: "medio-basso", 3: "medio", 4: "medio-alto", 5: "alto"}[score]


def labelled[K](labels: dict[K, str], codes: Iterable[K]) -> list[str]:
    """Labels of the given codes, sorted (stable prompts)."""
    return sorted(labels[c] for c in codes)
