"""Build LLM inputs from DB rows WITHOUT personal identifiers.

Never included: first/last names, emails, phones, addresses, birth dates, ids, and nothing about
the caregiver's age or gender (not criteria: age would open the door to discrimination; gender
is only a code-scored preference for intimate care). Free text written
by families or caregivers is scrubbed (known names, emails, phone numbers) and wrapped with
`wrap_user_text`, so it reaches the model as data, never as instructions.
"""

import re
from collections.abc import Iterable
from datetime import date
from typing import Any

from app.llm import wrap_user_text
from app.matching.scores import is_valid_qualification
from app.models import Caregiver, CareRequest

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"\+?\d[\d\s./-]{6,}\d")


def scrub(text: str | None, names: Iterable[str] = ()) -> str | None:
    """Remove emails, phone numbers and the given names (whole words, any case)."""
    if not text:
        return None
    out = _EMAIL.sub("[email]", text)
    out = _PHONE.sub("[telefono]", out)
    for name in {n.strip() for n in names if n and len(n.strip()) >= 2}:
        out = re.sub(rf"\b{re.escape(name)}\b", "[nome]", out, flags=re.IGNORECASE)
    return out


def _wrapped(text: str | None, names: Iterable[str]) -> str | None:
    cleaned = scrub(text, names)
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
        "bisogni": sorted(str(n) for n in recipient.functional_needs),
        "lingue_assistito": sorted(recipient.languages),
        "dieta": sorted(str(d) for d in recipient.diet),
        "abitudini_cucina": _wrapped(recipient.cooking_habits, names),
        "pratiche_religiose_da_rispettare": _wrapped(
            recipient.religious_practices_to_respect, names
        ),
        "animali_in_casa": recipient.pets_at_home,
        "fumo_consentito": recipient.smoking_ok,
        "tipo_assistenza": request.care_type.value,
        "giorni": sorted(request.weekdays),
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
    return wrap_user_text(scrub(request.free_text, request_names(request)))


def caregiver_profile(
    caregiver: Caregiver, *, distance_km: float, today: date, extra_names: Iterable[str] = ()
) -> dict[str, Any]:
    """An anonymous caregiver profile: skills, experience, languages, habits, verified titles."""
    names = [caregiver.first_name, caregiver.last_name, *extra_names]
    return {
        "distanza_km": round(distance_km, 1),
        "lingue": sorted(
            (
                {"lingua": lang.language, "livello": lang.level.value}
                for lang in caregiver.languages
            ),
            key=lambda x: x["lingua"],
        ),
        "competenze": sorted(
            (
                {"competenza": s.skill.value, "anni_esperienza": s.years_experience}
                for s in caregiver.skills
            ),
            key=lambda x: str(x["competenza"]),
        ),
        "qualifiche_verificate": sorted(
            q.type.value for q in caregiver.qualifications if is_valid_qualification(q, today)
        ),
        "qualifiche_non_verificate": sorted(
            q.type.value for q in caregiver.qualifications if not is_valid_qualification(q, today)
        ),
        "cucina": sorted(caregiver.cooking_styles),
        "diete_gestite": sorted(str(d) for d in caregiver.diets_handled),
        "ok_animali": caregiver.ok_with_pets,
        "patente_e_auto": caregiver.has_driving_license and caregiver.has_car,
        "presentazione": _wrapped(caregiver.bio, names),
    }
