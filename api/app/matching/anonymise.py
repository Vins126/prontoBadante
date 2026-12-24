"""Build LLM inputs from DB rows WITHOUT personal identifiers.

Never included: first/last names, emails, phones, addresses, birth dates, ids, and nothing about
the caregiver's age or gender (not criteria: age would open the door to discrimination; gender
is only a code-scored preference for intimate care). Free text written by families or
caregivers is scrubbed (known names and streets, emails, phone numbers) and wrapped with
`wrap_user_text`, so it reaches the model as data, never as instructions.
"""

import re
from collections.abc import Iterable
from datetime import date
from typing import Any

from app.llm import wrap_user_text
from app.matching import labels
from app.matching.scores import is_valid_qualification
from app.models import Caregiver, CareRequest

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"\+?\d[\d\s./-]{6,}\d")
_YEARS = re.compile(r"(19|20)\d\d\s*[-/]\s*(19|20)\d\d")  # "2015-2020": experience, not a phone
# Parts of surnames that are also common words: "De Luca" hides "Luca", never every "de".
_PARTICLES = {"dal", "dalla", "degli", "dei", "del", "della", "delle", "dello", "van", "von"}


def _hide_phone(match: re.Match[str]) -> str:
    return match.group() if _YEARS.fullmatch(match.group()) else "[telefono]"


def _name_parts(names: Iterable[str]) -> list[str]:
    """Whole names and, for compound ones, each part ("Maria Elena" is often just "Maria")."""
    found: set[str] = set()
    for name in (n.strip() for n in names if n):
        if len(name) >= 2:
            found.add(name)
        found.update(
            part
            for part in re.split(r"[\s-]+", name)
            if len(part) >= 3 and part.lower() not in _PARTICLES
        )
    return sorted(found, key=lambda n: (-len(n), n))  # longest first


def scrub(
    text: str | None, names: Iterable[str] = (), streets: Iterable[str | None] = ()
) -> str | None:
    """Remove emails, phone numbers, the given streets (with the house number) and the given
    names, also in part (whole words, any case)."""
    if not text:
        return None
    out = _EMAIL.sub("[email]", text)
    for street in filter(None, streets):
        number = r"(?:,?\s*(?:n\.?\s*)?\d+(?:\s?/\s?\w+|[a-z])?\b)?"
        out = re.sub(rf"\b{re.escape(street)}\b{number}", "[indirizzo]", out, flags=re.IGNORECASE)
    out = _PHONE.sub(_hide_phone, out)
    for name in _name_parts(names):
        out = re.sub(rf"\b{re.escape(name)}\b", "[nome]", out, flags=re.IGNORECASE)
    return out


def _wrapped(text: str | None, names: Iterable[str], *streets: str | None) -> str | None:
    cleaned = scrub(text, names, streets)
    return wrap_user_text(cleaned) if cleaned else None


def request_names(request: CareRequest) -> list[str]:
    return [
        request.requester.first_name,
        request.requester.last_name,
        request.care_recipient.first_name,
    ]


def request_form(request: CareRequest, *, today: date) -> dict[str, Any]:
    """The structured part of a family request, for the extract and judge prompts."""
    recipient = request.care_recipient
    names = request_names(request)
    return {
        "eta_assistito": today.year - recipient.birth_year,
        "bisogni": labels.labelled(labels.NEED, recipient.functional_needs),
        "lingue_assistito": sorted(labels.language(code) for code in recipient.languages),
        "dieta": labels.labelled(labels.DIET, recipient.diet),
        "abitudini_cucina": _wrapped(recipient.cooking_habits, names, recipient.street),
        "pratiche_religiose_da_rispettare": _wrapped(
            recipient.religious_practices_to_respect, names, recipient.street
        ),
        "animali_in_casa": recipient.pets_at_home,
        "fumo_consentito": recipient.smoking_ok,
        "tipo_assistenza": labels.CARE_TYPE[request.care_type],
        "giorni": [labels.WEEKDAY[d] for d in sorted(request.weekdays)],
        "orario": (
            f"{request.start_time:%H:%M}-{request.end_time:%H:%M}"
            if request.start_time and request.end_time
            else None
        ),
        "periodo": {
            "dal": request.start_date.isoformat(),
            "al": request.end_date.isoformat() if request.end_date else None,
        },
        "serve_autista": request.needs_driver,
    }


def free_text(request: CareRequest) -> str:
    street = request.care_recipient.street
    return wrap_user_text(scrub(request.free_text, request_names(request), [street]))


def caregiver_profile(
    caregiver: Caregiver, *, distance_km: float, today: date, extra_names: Iterable[str] = ()
) -> dict[str, Any]:
    """An anonymous caregiver profile: skills, experience, languages, habits, verified titles."""
    names = [caregiver.first_name, caregiver.last_name, *extra_names]
    return {
        "distanza_km": round(distance_km, 1),
        "lingue": sorted(
            (
                {
                    "lingua": labels.language(lang.language),
                    "livello": labels.LANGUAGE_LEVEL[lang.level],
                }
                for lang in caregiver.languages
            ),
            key=lambda x: x["lingua"],
        ),
        "competenze": sorted(
            (
                {"competenza": labels.SKILL[s.skill], "anni_esperienza": s.years_experience}
                for s in caregiver.skills
            ),
            key=lambda x: str(x["competenza"]),
        ),
        "qualifiche_verificate": labels.labelled(
            labels.QUALIFICATION,
            (q.type for q in caregiver.qualifications if is_valid_qualification(q, today)),
        ),
        "qualifiche_non_verificate": labels.labelled(
            labels.QUALIFICATION,
            (q.type for q in caregiver.qualifications if not is_valid_qualification(q, today)),
        ),
        # Free text from the public form, like the bio: scrubbed and wrapped as data.
        "cucina": _wrapped(", ".join(sorted(caregiver.cooking_styles)), names, caregiver.street),
        "diete_gestite": labels.labelled(labels.DIET, caregiver.diets_handled),
        "accetta_animali_in_casa": caregiver.ok_with_pets,
        "patente_e_auto": caregiver.has_driving_license and caregiver.has_car,
        "presentazione": _wrapped(caregiver.bio, names, caregiver.street),
    }
