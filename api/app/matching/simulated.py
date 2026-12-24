"""Answers written by rules, for the demo without a key (`app/llm/demo.py`).

They read the same anonymised data as the model, follow the same written rubric (`criteria.py`)
and only state facts found there. They are a stand-in, not a second model: free text is ignored.
"""

import json
from typing import Any

from app.llm import Prompt
from app.matching import labels
from app.matching.criteria import SoftCriterion
from app.matching.service import NEED_SKILL
from app.models.enums import LanguageLevel

_SKILL_FOR = {labels.NEED[need]: labels.SKILL[skill] for need, skill in NEED_SKILL.items()}
_LEVEL_SCORE = {
    labels.LANGUAGE_LEVEL[LanguageLevel.BASIC]: 2,
    labels.LANGUAGE_LEVEL[LanguageLevel.INTERMEDIATE]: 3,
    labels.LANGUAGE_LEVEL[LanguageLevel.FLUENT]: 5,
    labels.LANGUAGE_LEVEL[LanguageLevel.NATIVE]: 5,
}
_RESPECT = "pratiche religiose"
_LONGEST_REASON = 300


def answer(prompt: Prompt) -> dict[str, Any]:
    data = _json_blocks(prompt.user)
    if prompt.name == "extract":
        return _extract(data[0])
    if prompt.name == "judge":
        _, request, profile = data
        return _judge(request, profile)
    if prompt.name == "explain":
        return {"candidates": [_explain(candidate) for candidate in data[1]]}
    raise ValueError(f"no rules for the prompt {prompt.name!r}")


def _json_blocks(text: str) -> list[Any]:
    """The JSON values of a prompt, each on its own line (see the `build` of every prompt)."""
    return [json.loads(line) for line in text.splitlines() if line.startswith(("{", "["))]


def _listed(items: list[str]) -> str:
    return ", ".join(items)


def _extract(form: dict[str, Any]) -> dict[str, Any]:
    needs = form["bisogni"]
    must = [f"Dieta: {diet}" for diet in form["dieta"]]
    if form["serve_autista"]:
        must.append("Patente e auto")
    if form["animali_in_casa"]:
        must.append("Accetta animali in casa")
    return {
        "summary": f"Persona di {form['eta_assistito']} anni. "
        f"Tipo di assistenza richiesta: {form['tipo_assistenza']}.",
        "needs": needs[:12],
        "must_haves": must[:8],
        "nice_to_haves": [],
        "free_text_signals": [],
    }


def _judge(request: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    years = {c["competenza"]: c["anni_esperienza"] for c in profile["competenze"]}
    judged = {
        SoftCriterion.SKILLS_FIT: _skills(request["bisogni"], years),
        SoftCriterion.EXPERIENCE: _experience(request["bisogni"], years),
        SoftCriterion.LANGUAGE: _language(request["lingue_assistito"], profile["lingue"]),
        SoftCriterion.HABITS: _diets(request["dieta"], profile["diete_gestite"]),
        SoftCriterion.RELIGIOUS_RESPECT: _religious_respect(request, profile),
    }
    return {
        criterion.value: {"score": score, "reason": reason[:_LONGEST_REASON]}
        for criterion, (score, reason) in judged.items()
    }


def _skills(needs: list[str], years: dict[str, int]) -> tuple[int, str]:
    missing = [need for need in needs if _SKILL_FOR[need] not in years]
    if not missing:
        return 5, "Ha le competenze per tutti i bisogni indicati."
    covered = len(needs) - len(missing)
    score = 1 + round(3 * covered / len(needs))
    return score, f"Copre {covered} bisogni su {len(needs)}. Mancano: {_listed(missing)}."


def _experience(needs: list[str], years: dict[str, int]) -> tuple[int, str]:
    useful = {s: years[s] for s in sorted({_SKILL_FOR[n] for n in needs}) if s in years}
    if not useful or not max(useful.values()):
        return 1, "Non dichiara anni di esperienza nei bisogni indicati."
    skill = max(useful, key=lambda s: useful[s])
    longest = useful[skill]
    score = 2 if longest < 3 else 3 if longest < 6 else 4 if longest < 12 else 5
    unit = "anno" if longest == 1 else "anni"
    return score, f"{longest} {unit} di esperienza utile: {skill}."


def _language(spoken: list[str], languages: list[dict[str, str]]) -> tuple[int, str]:
    shared = [lang for lang in languages if lang["lingua"] in spoken]
    if not shared:
        return 1, f"Non parla la lingua dell'assistito ({_listed(spoken)})."
    best = max(shared, key=lambda lang: _LEVEL_SCORE[lang["livello"]])
    return (
        _LEVEL_SCORE[best["livello"]],
        f"Lingua in comune: {best['lingua']}, livello {best['livello'].lower()}.",
    )


def _diets(asked: list[str], handled: list[str]) -> tuple[int, str]:
    if not asked:
        return 3, "Nessuna dieta particolare richiesta."
    missing = [diet for diet in asked if diet not in handled]
    if not missing:
        return 5, f"Ha già gestito la dieta richiesta: {_listed(asked)}."
    return (
        1 if len(missing) == len(asked) else 3,
        f"Non dichiara esperienza con la dieta richiesta: {_listed(missing)}.",
    )


def _religious_respect(request: dict[str, Any], profile: dict[str, Any]) -> tuple[int, str]:
    if not request["pratiche_religiose_da_rispettare"]:
        return 3, "Nessuna pratica religiosa da rispettare indicata."
    if _RESPECT in (profile["presentazione"] or "").lower():
        return 5, "Scrive di rispettare le pratiche religiose della famiglia."
    return 1, "Non dice se può rispettare le pratiche religiose richieste."


# Best and worst first, in words (`labels.judgement`).
_HIGH = [labels.judgement(5), labels.judgement(4)]
_LOW = [labels.judgement(1), labels.judgement(2)]
# Told with the facts of the profile below, or not worth a line of their own.
_OWN_WORDS = {
    labels.CRITERION[c]
    for c in (
        SoftCriterion.PROXIMITY,
        SoftCriterion.QUALIFICATIONS,
        SoftCriterion.INTIMATE_CARE_PREFERENCE,
    )
}


def _explain(candidate: dict[str, Any]) -> dict[str, Any]:
    judgements = {k: v for k, v in candidate["giudizi"].items() if k not in _OWN_WORDS}

    def told(words: list[str]) -> list[str]:
        return [v["motivo"] for word in words for v in judgements.values() if v["giudizio"] == word]

    profile = candidate["profilo"]
    km = str(candidate["distanza_km"]).replace(".", ",")
    distance = f"Abita a {km} km." if candidate["distanza_km"] else "Abita nello stesso comune."
    far = candidate["giudizi"][labels.CRITERION[SoftCriterion.PROXIMITY]]["giudizio"] in _LOW
    strengths = told(_HIGH)[:3]
    if profile["qualifiche_verificate"]:
        strengths.append(f"Qualifiche verificate: {_listed(profile['qualifiche_verificate'])}.")
    if not far:
        strengths.insert(1, distance)
    if len(strengths) < 2:
        strengths.append("Rispetta tutti i requisiti indispensabili della richiesta.")
    if len(strengths) < 2:
        strengths.append("È disponibile nei giorni e negli orari richiesti.")
    weaknesses = told(_LOW)[:2]
    if far:
        weaknesses.append(f"{distance[:-1]}, vicino al limite che accetta.")
    if not weaknesses:
        weaknesses.append("Nessun punto debole nei dati: da conoscere con un colloquio.")
    return {"ref": candidate["ref"], "strengths": strengths[:4], "weaknesses": weaknesses[:3]}
