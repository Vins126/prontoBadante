"""The conversation of ADR 0011: consent first, everything confirmed, a person at any moment."""

from datetime import date, time

import pytest

from app.models.enums import AvailabilityType, FunctionalNeed, Relationship
from app.phone.questionnaire import CARE, CONSENT, CONTACT, Call, Next, Outcome, fixed_sentences

TODAY = date(2026, 12, 23)

ANNA = ["mi chiamo Anna", "sì", "zero zero zero, uno due tre, quattro cinque sei sette", "sì"]
CARE_ANSWERS = [
    *("per mia madre", "sì"),
    *("Maria", "sì"),
    *("nel 1942", "sì"),
    *("a Bologna", "esatto"),
    *("lavarsi e cucinare", "sì"),
    *("qualche ora", "sì"),
    *("dal lunedì al venerdì", "sì"),
    *("alle nove", "sì"),
    *("alle 13", "sì"),
    *("da lunedì", "va bene"),
]


def _call(*said: str, person: bool = False, caller: str | None = None) -> tuple[Call, list[str]]:
    call = Call(today=TODAY, person_available=person, caller=caller)
    spoken = [" ".join(say.text for say in call.start().say)]
    for text in said:
        turn = call.hear(text)
        spoken.append(" ".join(say.text for say in turn.say))
        assert call.finished == (turn.then is not Next.LISTEN)
    return call, spoken


def test_a_whole_call_becomes_a_draft() -> None:
    call, spoken = _call(*ANNA, "sì", *CARE_ANSWERS)
    assert call.finished
    assert call.outcome is Outcome.DRAFT
    assert (call.first_name, call.phone) == ("Anna", "+390001234567")
    answers = call.answers
    assert answers.relationship_to_recipient is Relationship.CHILD
    assert answers.recipient_first_name == "Maria"
    assert answers.birth_year == 1942
    assert answers.municipality_code == "037006"
    assert answers.functional_needs == [FunctionalNeed.PERSONAL_HYGIENE, FunctionalNeed.COOKING]
    assert answers.care_type is AvailabilityType.HOURLY
    assert answers.weekdays == [1, 2, 3, 4, 5]
    assert (answers.start_time, answers.end_time) == (time(9), time(13))
    assert answers.start_date == date(2026, 12, 28)
    assert answers.private_room_available is None
    # What is repeated is what was understood.
    everything = " ".join(spoken)
    for text in (
        "0 0 0 1 2 3 4 5 6 7",
        "Abita a Bologna.",
        "igiene personale e cucinare",
        "Arriva alle 9 del mattino",
        "lunedì 28 dicembre 2026",
    ):
        assert text in everything
    assert "solo dopo cominceremo a cercare" in spoken[-1]


def test_it_says_at_once_that_it_is_automatic_and_how_to_reach_a_person() -> None:
    _, [welcome] = _call()
    assert "assistente automatico, non una persona" in welcome
    assert "prema zero" in welcome
    assert "centododici" in welcome


def test_no_question_on_health_before_the_consent() -> None:
    call, spoken = _call(*ANNA)
    assert spoken[-1] == CONSENT.text
    before = " ".join(spoken)
    assert not any(question.ask in before for question in CARE)

    call, spoken = _call(*ANNA, "no")
    assert call.finished
    assert call.outcome is Outcome.CALLBACK
    assert call.answers.model_dump(exclude_defaults=True) == {"requester_first_name": "Anna"}
    assert "non le faccio altre domande" in spoken[-1]


def test_an_unclear_consent_is_not_a_yes() -> None:
    call, spoken = _call(*ANNA, "mah, dipende")
    assert "Dica sì se possiamo" in spoken[-1]
    call.hear("boh")
    assert call.outcome is Outcome.CALLBACK


def test_a_no_repeats_the_question_and_keeps_nothing() -> None:
    call, spoken = _call(*ANNA, "sì", "per mio marito", "no")
    assert "riproviamo" in spoken[-1]
    assert call.answers.relationship_to_recipient is None
    call.hear("per mia madre")
    assert call.answers.relationship_to_recipient is None  # not confirmed yet
    call.hear("sì")
    assert call.answers.relationship_to_recipient is Relationship.CHILD


def test_an_answer_not_understood_twice_is_left_to_the_operator() -> None:
    call, spoken = _call(*ANNA, "sì", "per mia madre", "?", "?", person=True)
    assert "questo lo chiederà l'operatore" in spoken[-1]
    assert "Come si chiama la persona da assistere?" in spoken[-1]
    for text in ("si chiama Maria", "sì"):
        call.hear(text)
    assert not call.finished
    assert call.answers.recipient_first_name == "Maria"
    # Heard, but never confirmed: not kept.
    assert call.answers.relationship_to_recipient is None


def test_a_doubtful_yes_is_not_a_failed_answer() -> None:
    # Wrong once, then right, then one yes not heard: still on the same question.
    call, spoken = _call("mi chiamo Anna", "sì", "0001234568", "no", "0001234567", "?", person=True)
    assert "Dica sì oppure no" in spoken[-1]
    call.hear("sì")
    assert call.phone == "+390001234567"


def test_two_questions_left_out_in_a_row_reach_a_person() -> None:
    call, spoken = _call(*ANNA, "sì", "ehm", "ehm", "1942", "1942", person=True)
    assert "Le passo subito una persona" in spoken[-1]
    assert call.outcome is Outcome.CALLBACK
    # Not in a row: the count starts again.
    call, _ = _call(
        *(*ANNA, "sì", "ehm", "ehm", "si chiama Maria", "sì", "ehm", "ehm", "Bologna"), person=True
    )
    assert not call.finished


def test_silence_twice_reaches_a_person() -> None:
    _, spoken = _call(*ANNA, "sì", "", "", person=True)
    assert "Le passo subito una persona" in spoken[-1]


@pytest.mark.parametrize("said", [("0001234567", "?", "?"), ("0001234567", "sì", "?", "?")])
def test_the_number_and_the_consent_are_never_left_out(said: tuple[str, ...]) -> None:
    call, spoken = _call("mi chiamo Anna", "sì", *said, person=True)
    assert "Le passo subito una persona" in spoken[-1]
    assert call.outcome is not Outcome.DRAFT


@pytest.mark.parametrize("asked", ["operatore", "0", "vorrei parlare con qualcuno"])
@pytest.mark.parametrize("after", range(0, 6))
def test_a_person_at_any_moment(asked: str, after: int) -> None:
    said = [*ANNA, "sì", "per mia madre"][:after]
    call, _ = _call(*said, person=True)
    assert call.hear(asked).then is Next.PERSON


def test_out_of_hours_only_the_number_is_asked() -> None:
    call, spoken = _call("operatore")
    assert "A quale numero" in spoken[-1]
    call.hear("0001234567")
    assert call.hear("sì").then is Next.END
    assert call.outcome is Outcome.CALLBACK

    known, spoken = _call("operatore", caller="+390001234567")
    assert known.finished
    assert "La richiamerà un operatore" in spoken[-1]


def test_who_cannot_be_called_back_leaves_nothing() -> None:
    call, _ = _call("operatore", "non lo so", "")
    assert call.finished
    assert call.outcome is Outcome.NOTHING


def test_a_line_that_drops_leaves_only_the_confirmed_answers() -> None:
    call, _ = _call(*ANNA, "sì", "per mia madre", "sì", "Maria")
    assert not call.finished
    assert call.outcome is Outcome.DRAFT
    assert call.answers.recipient_first_name is None


def test_known_number_and_self_and_live_in_change_the_questions() -> None:
    call, spoken = _call(
        *("Rosa", "sì", "sì", "per me", "sì", "1940", "sì", "Forlì", "sì", "cucinare", "sì"),
        *("in convivenza", "sì", "tutti i giorni", "sì", "sì", "subito", "1"),
        caller="0001234567",
    )
    everything = " ".join(spoken)
    assert call.finished
    assert "A quale numero" not in everything
    assert "Come si chiama la persona" not in everything
    assert "A che ora" not in everything
    assert call.answers.private_room_available is True


def test_a_finished_call_takes_no_more_answers() -> None:
    call, _ = _call("operatore", person=True)
    with pytest.raises(RuntimeError):
        call.hear("sì")


def test_the_fixed_sentences_have_one_name_each() -> None:
    clips = [say.clip for say in fixed_sentences()]
    assert None not in clips
    assert len(set(clips)) == len(clips)
    assert len(clips) == 15 + 2 * len((*CONTACT, *CARE))
