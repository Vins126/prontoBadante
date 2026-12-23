"""The conversation of one call, without audio and without a database.

`Call.start()` and `Call.hear()` give what to say next and whether the call goes on. The rules are
the ones of ADR 0011: consent before any question about health, every answer repeated and confirmed,
a person at any moment. An answer not understood twice is left to the operator, who calls anyway;
two questions left out in a row, or a caller who says nothing, and the call goes to a person.
"""

import enum
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, time
from typing import Any

from app.models.enums import AvailabilityType, Relationship
from app.phone import understand
from app.schemas.phone import PhoneAnswers

MAX_FAILURES = 2  # for one question; and as many doubtful yes or no for each answer repeated
MAX_LEFT_OUT = 2  # questions in a row


class Next(enum.StrEnum):
    LISTEN = "listen"
    PERSON = "person"  # hand the call to an operator
    END = "end"  # say goodbye and hang up


class Outcome(enum.StrEnum):
    DRAFT = "draft"  # consent given: the confirmed answers are kept
    CALLBACK = "callback"  # only a name and a phone
    NOTHING = "nothing"


@dataclass(frozen=True)
class Say:
    """`clip` names a fixed sentence, recorded once by a person. None: made of the answers."""

    text: str
    clip: str | None = None


@dataclass(frozen=True)
class Turn:
    say: tuple[Say, ...]
    then: Next = Next.LISTEN


@dataclass(frozen=True)
class Question:
    key: str
    ask: str
    again: str  # with an example, after an answer not understood
    understand: Callable[[str, date], Any]
    repeat: Callable[[Any], str] | None  # None: a yes or no, already explicit
    when: Callable[[dict[str, Any]], bool] = lambda answers: True
    hint: str | None = None


_RELATIONSHIP_NAMES = {
    Relationship.SELF: "per lei",
    Relationship.CHILD: "per un suo genitore",
    Relationship.SPOUSE: "per suo marito, sua moglie o chi vive con lei",
    Relationship.RELATIVE: "per un parente",
    Relationship.FRIEND: "per un amico o un vicino",
    Relationship.SOCIAL_WORKER: "per una persona che segue come assistente sociale",
    Relationship.OTHER: "per un'altra persona",
}
_CARE_TYPE_NAMES = {
    AvailabilityType.LIVE_IN: "una persona che vive in casa",
    AvailabilityType.DAY: "di giorno",
    AvailabilityType.NIGHT: "di notte",
    AvailabilityType.HOURLY: "per alcune ore",
}


def _join(names: list[str]) -> str:
    return " e ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def _spoken_days(days: list[int]) -> str:
    if len(days) == 7:
        return "tutti i giorni"
    return _join([understand.WEEKDAYS[day - 1] for day in days])


def _spoken_time(value: time) -> str:
    """With the part of the day: "alle 3" is where a mistake would hide."""
    if value.hour < 6:
        part = " di notte"
    elif value.hour < 12:
        part = " del mattino"
    else:
        part = ""
    minutes = f" e {value.minute}" if value.minute else ""
    return f"alle {value.hour}{minutes}{part}"


def _spoken_date(value: date) -> str:
    day = "primo" if value.day == 1 else str(value.day)
    weekday = understand.WEEKDAYS[value.weekday()]
    return f"{weekday} {day} {understand.MONTHS[value.month - 1]} {value.year}"


def _not_live_in(answers: dict[str, Any]) -> bool:
    return answers.get("care_type") is not AvailabilityType.LIVE_IN


FIRST_NAME = Question(
    "requester_first_name",
    "Come si chiama? Per esempio: mi chiamo Anna.",
    "Dica tutta la frase, per esempio: mi chiamo Anna.",
    lambda text, today: understand.person_name(text),
    lambda name: f"Lei si chiama {name}.",
)
PHONE = Question(
    "phone",
    "A quale numero possiamo richiamarla? Lo scriva sulla tastiera e poi prema cancelletto, "
    "oppure lo dica una cifra alla volta.",
    "Scriva il numero con i tasti del telefono. Alla fine prema cancelletto.",
    lambda text, today: understand.phone_number(text),
    lambda phone: f"Il numero è {' '.join(phone.removeprefix('+39'))}.",
)
# Contact first: a call that drops can be called back. Nothing here is about health.
CONTACT = (FIRST_NAME, PHONE)

CARE = (
    Question(
        "relationship_to_recipient",
        "Per chi cerca assistenza? Per lei, per un genitore, per suo marito o sua moglie, "
        "o per un'altra persona?",
        "Per esempio: per mia madre, oppure: per me.",
        lambda text, today: understand.relationship(text),
        lambda value: f"Cerca assistenza {_RELATIONSHIP_NAMES[value]}.",
        hint="Per me, per mia madre, mio padre, mio marito, mia moglie, mia nonna.",
    ),
    Question(
        "recipient_first_name",
        "Come si chiama la persona da assistere? Per esempio: si chiama Maria.",
        "Dica tutta la frase, per esempio: si chiama Maria.",
        lambda text, today: understand.person_name(text),
        lambda name: f"La persona da assistere si chiama {name}.",
        when=lambda answers: answers.get("relationship_to_recipient") is not Relationship.SELF,
    ),
    Question(
        "birth_year",
        "In che anno è nata la persona da assistere?",
        "Mi dica solo l'anno, per esempio: millenovecentoquaranta.",
        understand.birth_year,
        lambda year: f"È nata nel {year}.",
        hint="È nata nel millenovecentoquaranta, nel 1938.",
    ),
    Question(
        "municipality_code",
        "In quale comune abita?",
        "Mi dica solo il nome del comune, per esempio: Bologna.",
        lambda text, today: understand.municipality(text),
        lambda place: f"Abita a {place['name']}.",
        hint="Abita a Bologna, a Modena, a Imola, a Reggio Emilia.",
    ),
    Question(
        "functional_needs",
        "In che cosa serve aiuto? Per esempio: lavarsi, vestirsi, camminare, prendere le "
        "medicine, cucinare, le pulizie, la compagnia.",
        "Dica una o più cose, per esempio: lavarsi e cucinare.",
        lambda text, today: understand.needs(text),
        lambda found: f"Serve aiuto per: {_join([understand.NEED_NAMES[n] for n in found])}.",
        hint="Lavarsi, vestirsi, camminare, medicine, "
        "cucinare, mangiare, bagno, pulizie, spesa, compagnia.",
    ),
    Question(
        "care_type",
        "Quando deve esserci la badante? Di giorno, di notte, solo per alcune ore, oppure "
        "vivendo in casa?",
        "Dica: di giorno, di notte, alcune ore, oppure: in convivenza.",
        lambda text, today: understand.care_type(text),
        lambda value: f"Le serve {_CARE_TYPE_NAMES[value]}.",
        hint="Di giorno, di notte, alcune ore, in convivenza.",
    ),
    Question(
        "weekdays",
        "In quali giorni della settimana?",
        "Per esempio: dal lunedì al venerdì, oppure: tutti i giorni.",
        lambda text, today: understand.weekdays(text),
        lambda days: f"I giorni sono: {_spoken_days(days)}.",
        hint="Lunedì, martedì, mercoledì, giovedì, venerdì, sabato, domenica, tutti i giorni.",
    ),
    Question(
        "start_time",
        "A che ora deve arrivare?",
        "Mi dica solo l'ora di arrivo, per esempio: alle nove.",
        lambda text, today: understand.clock_time(text),
        lambda value: f"Arriva {_spoken_time(value)}.",
        when=_not_live_in,
        hint="Alle nove, alle 13, alle 15 e 30.",
    ),
    Question(
        "end_time",
        "E a che ora può andare via?",
        "Mi dica solo l'ora in cui va via, per esempio: alle tredici.",
        lambda text, today: understand.clock_time(text),
        lambda value: f"Va via {_spoken_time(value)}.",
        when=_not_live_in,
        hint="Alle nove, alle 13, alle 15 e 30.",
    ),
    Question(
        "private_room_available",
        "C'è una stanza solo per la badante? Dica sì o no.",
        "Dica sì oppure no. Può anche premere uno per sì e due per no.",
        lambda text, today: understand.yes_or_no(text),
        None,
        when=lambda answers: answers.get("care_type") is AvailabilityType.LIVE_IN,
    ),
    Question(
        "start_date",
        "Da quando serve assistenza?",
        "Per esempio: da subito, da lunedì, oppure: dal quindici gennaio.",
        understand.start_date,
        lambda value: f"Si comincia {_spoken_date(value)}.",
        hint="Da subito, da lunedì, dal 15 gennaio, dal primo febbraio.",
    ),
)

WELCOME = Say(
    "Buongiorno, qui prontoBadante. Sono un assistente automatico, non una persona. "
    "Le faccio qualche domanda e poi un operatore la richiama. "
    "Per parlare con una persona dica operatore, o prema zero, in qualsiasi momento. "
    "Se è un'emergenza riagganci e chiami il centododici.",
    "welcome",
)
CONSENT = Say(
    "Ora le farei domande sulla persona da assistere e sull'aiuto che le serve. Sono dati sulla "
    "salute: li usiamo solo per trovare una badante, li legge un operatore e la telefonata non "
    "viene registrata. È d'accordo? Dica sì o no.",
    "consent",
)
CONSENT_AGAIN = Say(
    "Dica sì se possiamo farle queste domande, oppure no. Può premere uno per sì e due per no.",
    "consent-again",
)
IS_IT_RIGHT = Say("È giusto? Dica sì o no.", "right")
IS_IT_RIGHT_AGAIN = Say("Dica sì oppure no. Può premere uno per sì e due per no.", "right-again")
SORRY = Say("Mi scusi, non ho capito.", "sorry")
LET_US_RETRY = Say("Mi scusi, riproviamo.", "retry")
LEFT_OUT = Say("Non importa, questo lo chiederà l'operatore. Andiamo avanti.", "left_out")
TO_A_PERSON = Say("Le passo subito una persona. Resti in linea.", "person")
WILL_CALL = Say("La richiamerà un operatore. Grazie, arrivederci.", "will_call")
NO_PROBLEM = Say(
    "Va bene, non le faccio altre domande. La richiamerà un operatore. Grazie, arrivederci.",
    "no_consent",
)
DONE = Say(
    "Grazie, ho finito. Un operatore la richiama per controllare le risposte insieme a lei: "
    "solo dopo cominceremo a cercare. Arrivederci.",
    "done",
)
BUSY = Say(
    "In questo momento tutte le linee sono occupate. Provi a richiamare tra qualche minuto. "
    "Arrivederci.",
    "busy",
)
NOBODY = Say("In questo momento non riesco a passarle una persona.", "nobody")
NO_CONTACT = Say(
    "Non sono riuscito a capire il suo numero. Provi a richiamare più tardi. Arrivederci.",
    "no_contact",
)


def fixed_sentences() -> list[Say]:
    """What a person records once: the script for the studio."""
    questions = [
        say
        for question in (*CONTACT, *CARE)
        for say in (
            Say(question.ask, question.key),
            Say(question.again, f"{question.key}-again"),
        )
    ]
    return [
        *(WELCOME, CONSENT, CONSENT_AGAIN, IS_IT_RIGHT, IS_IT_RIGHT_AGAIN, SORRY, LET_US_RETRY),
        *(LEFT_OUT, TO_A_PERSON, WILL_CALL, NO_PROBLEM, DONE, NO_CONTACT, NOBODY, BUSY),
        *questions,
    ]


class Call:
    """One call. `person_available` says whether an operator can take it now."""

    def __init__(self, *, today: date, person_available: bool, caller: str | None = None) -> None:
        self._today = today
        self._person_available = person_available
        self._answers: dict[str, Any] = {}
        if caller and (phone := understand.phone_number(caller)):
            self._answers["phone"] = phone
        self._consent = False
        self._asking_consent = False
        self._only_contact = False
        self._question: Question | None = None
        self._heard: Any = None  # understood, waiting for the caller's yes
        self._failures = 0
        self._doubts = 0  # about the yes or no to the answer just repeated
        self._spoke = False  # since the last answer kept: a noise nobody understood is not silence
        self._left_out: list[str] = []
        self._left_in_a_row = 0
        self.finished = False

    # -- what is kept -------------------------------------------------------------------------

    @property
    def outcome(self) -> Outcome:
        """Also right when the line drops half way: only confirmed answers count."""
        if "phone" not in self._answers:
            return Outcome.NOTHING
        if self._consent and any(question.key in self._answers for question in CARE):
            return Outcome.DRAFT
        return Outcome.CALLBACK

    @property
    def phone(self) -> str | None:
        return self._answers.get("phone")

    @property
    def first_name(self) -> str | None:
        return self._answers.get("requester_first_name")

    @property
    def answers(self) -> PhoneAnswers:
        care = {q.key: self._answers[q.key] for q in CARE if q.key in self._answers}
        if place := care.get("municipality_code"):
            care["municipality_code"] = place["istat_code"]
        return PhoneAnswers(requester_first_name=self.first_name, **care)

    @property
    def hint(self) -> str | None:
        """Words that help the recognition of an answer that is not a yes or a no."""
        return self._question.hint if self._question else None

    # -- the conversation ----------------------------------------------------------------------

    def start(self) -> Turn:
        return self._ask_next(WELCOME)

    def nobody_answered(self) -> Turn:
        """Instead of `start`, when the operators' phone rang in vain: only a number to call."""
        self._person_available = False
        turn = self._to_a_person()
        return Turn((NOBODY, *turn.say), turn.then)

    def no_free_line(self) -> Turn:
        """Instead of `start`, with too many calls at once. A known number is called back."""
        return self._finish(WILL_CALL if "phone" in self._answers else BUSY)

    def hear(self, text: str) -> Turn:
        """The words of the caller, or the keys pressed. Empty: silence."""
        if self.finished:
            raise RuntimeError("the call is over")
        waiting_for_yes = self.expects_yes_or_no
        self._spoke = self._spoke or bool(text.strip())
        if text.strip() == "0" or understand.wants_a_person(text):
            return self._to_a_person()
        if waiting_for_yes:
            text = {"1": "sì", "2": "no"}.get(text.strip(), text)
        if self._asking_consent:
            return self._hear_consent(text)
        if self._heard is not None:
            return self._hear_confirmation(text)
        return self._hear_answer(text)

    @property
    def expects_yes_or_no(self) -> bool:
        """One key is a whole answer: 1, 2, or 0 for a person."""
        only_yes_or_no = self._question is not None and self._question.repeat is None
        return self._asking_consent or self._heard is not None or only_yes_or_no

    def _hear_consent(self, text: str) -> Turn:
        answer = understand.yes_or_no(text)
        if answer is None:
            return self._failed(CONSENT_AGAIN)
        self._asking_consent = False
        self._failures = 0
        self._spoke = False
        if not answer:
            return self._finish(NO_PROBLEM)
        self._consent = True
        return self._ask_next()

    def _hear_answer(self, text: str) -> Turn:
        question = self._question
        assert question is not None
        value = question.understand(text, self._today)
        if value is None:
            return self._failed(Say(question.again, f"{question.key}-again"))
        if question.repeat is None:
            return self._keep(value)
        self._heard = value
        self._doubts = 0
        return Turn((Say(question.repeat(value)), IS_IT_RIGHT))

    def _hear_confirmation(self, text: str) -> Turn:
        question = self._question
        assert question is not None
        answer = understand.yes_or_no(text)
        if answer is None:
            self._doubts += 1
            if self._doubts < MAX_FAILURES:
                return Turn((SORRY, IS_IT_RIGHT_AGAIN))
            return self._give_up()
        if answer:
            return self._keep(self._heard)
        self._heard = None
        return self._failed(Say(question.again, f"{question.key}-again"), LET_US_RETRY)

    def _keep(self, value: Any) -> Turn:
        assert self._question is not None
        self._answers[self._question.key] = value
        self._left_in_a_row = 0
        return self._next_question()

    def _next_question(self, *before: Say) -> Turn:
        self._question = None
        self._heard = None
        self._failures = 0
        self._spoke = False
        return self._ask_next(*before)

    def _ask_next(self, *before: Say) -> Turn:
        if self._only_contact:
            return self._finish(WILL_CALL)
        for question in (*CONTACT, *CARE):
            if question in CARE and not self._consent:
                self._asking_consent = True
                return Turn((*before, CONSENT))
            done = question.key in self._answers or question.key in self._left_out
            if not done and question.when(self._answers):
                self._question = question
                return Turn((*before, Say(question.ask, question.key)))
        return self._finish(DONE)

    def _failed(self, again: Say, sorry: Say = SORRY) -> Turn:
        self._failures += 1
        if self._failures < MAX_FAILURES:
            return Turn((sorry, again))
        return self._give_up()

    def _give_up(self) -> Turn:
        question = self._question
        needed = self._asking_consent or question is None or question is PHONE
        if needed or not self._spoke or self._left_in_a_row + 1 >= MAX_LEFT_OUT:
            return self._to_a_person()
        assert question is not None
        self._left_out.append(question.key)
        self._left_in_a_row += 1
        return self._next_question(LEFT_OUT)

    def _to_a_person(self) -> Turn:
        if self._person_available:
            self.finished = True
            return Turn((TO_A_PERSON,), Next.PERSON)
        if "phone" not in self._answers and self._question is not PHONE:
            # Out of hours the number is all that is needed. Asked once more, then goodbye.
            self._question, self._heard, self._failures = PHONE, None, 0
            self._asking_consent = False
            self._only_contact = True
            return Turn((Say(PHONE.ask, PHONE.key),))
        return self._finish(WILL_CALL if "phone" in self._answers else NO_CONTACT)

    def _finish(self, goodbye: Say) -> Turn:
        self.finished = True
        return Turn((goodbye,), Next.END)
