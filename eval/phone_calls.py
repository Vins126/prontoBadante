"""Invented calls to the voice assistant (ADR 0011, step 2): who calls has a synthetic voice.

    cd api && PHONE_VOICE_URL=http://localhost:5000 uv run python ../eval/phone_calls.py

Every answer is spoken by Piper, spoiled like a phone call (narrow band, G.711, noise), cut by the
line's own ear, written down by faster-whisper and given to the questionnaire. The caller answers
"yes" only when the assistant repeats the right thing. Synthetic voices are clearer than real old
people: good results here are needed, not enough.
"""

import argparse
import itertools
import json
import random
import statistics
import sys
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from app.config import get_settings
from app.phone.line import FRAME_BYTES, Ear, Pace
from app.phone.questionnaire import Call, Next, Say
from app.phone.speech import OurSpeech, resample

TODAY = date(2026, 12, 23)

# (first try, second try) for each question. The second is what the assistant suggests to say.
# For the phone it suggests the keys, which are never misheard.
CALLERS: list[dict[str, tuple[str, str]]] = [
    {
        "requester_first_name": ("Mi chiamo Anna", "Mi chiamo Anna"),
        "phone": ("zero zero zero, dodici, trentaquattro, cinquantasei", ""),
        "relationship_to_recipient": ("È per mia madre", "Per mia madre"),
        "recipient_first_name": ("Si chiama Maria", "Si chiama Maria"),
        "birth_year": ("È nata nel millenovecentoquaranta", "millenovecentoquaranta"),
        "municipality_code": ("Abita a Bologna", "Bologna"),
        "functional_needs": ("Ha bisogno di lavarsi, vestirsi e cucinare", "lavarsi e cucinare"),
        "care_type": ("Di giorno", "di giorno"),
        "weekdays": ("Dal lunedì al venerdì", "dal lunedì al venerdì"),
        "start_time": ("Alle nove", "alle nove"),
        "end_time": ("Alle tredici", "alle tredici"),
        "start_date": ("Da subito", "da subito"),
    },
    {
        "requester_first_name": ("Giuseppe", "Mi chiamo Giuseppe"),
        "phone": ("0 0 0, 7 8 9, 0 1 2 3", ""),
        "relationship_to_recipient": ("Serve a me", "per me"),
        "birth_year": ("Sono del trentotto", "millenovecentotrentotto"),
        "municipality_code": ("Modena", "Modena"),
        "functional_needs": ("Le pulizie, la spesa e un po' di compagnia", "le pulizie e la spesa"),
        "care_type": ("Solo per alcune ore", "alcune ore"),
        "weekdays": ("Il martedì e il giovedì", "martedì e giovedì"),
        "start_time": ("Alle quindici e trenta", "alle quindici e trenta"),
        "end_time": ("Alle diciotto", "alle diciotto"),
        "start_date": ("Dal quindici gennaio", "dal quindici gennaio"),
    },
    {
        "requester_first_name": ("Sono Francesca", "Mi chiamo Francesca"),
        "phone": ("tre tre tre, zero zero zero, uno due tre quattro", ""),
        "relationship_to_recipient": ("Per mio marito", "per mio marito"),
        "recipient_first_name": ("Luigi", "Si chiama Luigi"),
        "birth_year": ("Nel quarantacinque", "millenovecentoquarantacinque"),
        "municipality_code": ("A Casalecchio di Reno", "Casalecchio di Reno"),
        "functional_needs": ("Camminare e prendere le medicine", "camminare e le medicine"),
        "care_type": ("Vorrei una persona che viva in casa", "in convivenza"),
        "weekdays": ("Tutti i giorni", "tutti i giorni"),
        "private_room_available": ("Sì, c'è", "sì"),
        "start_date": ("Dal primo febbraio", "dal primo febbraio"),
    },
    {
        "requester_first_name": ("Mi chiamo Marco", "Mi chiamo Marco"),
        "phone": ("zero cinque uno, zero zero, zero uno, due tre", ""),
        "relationship_to_recipient": ("Per mia nonna", "per mia nonna"),
        "recipient_first_name": ("Si chiama Teresa", "Si chiama Teresa"),
        "birth_year": ("Millenovecentotrentuno", "millenovecentotrentuno"),
        "municipality_code": ("Vive a Imola", "Imola"),
        "functional_needs": ("Andare in bagno e mangiare", "andare in bagno e mangiare"),
        "care_type": ("Di notte", "di notte"),
        "weekdays": ("Sabato e domenica", "sabato e domenica"),
        "start_time": ("Alle ventuno", "alle ventuno"),
        "end_time": ("Alle sette", "alle sette"),
        "start_date": ("Da lunedì", "da lunedì"),
    },
]
YES = ("Sì", "Sì, è giusto", "Esatto", "Sì sì")
NO = ("No", "No, è sbagliato", "No, non è giusto")

# How the sound is spoiled: speed of the voice, then noise against voice in decibel.
LINES: dict[str, tuple[float, str | None, float]] = {
    "good line": (1.0, None, 0),
    "slow and low voice": (0.82, "hiss", 25),
    "noisy line": (1.0, "hiss", 12),
    "television far": (0.92, "voices", 20),
    "television near": (0.92, "voices", 12),
}


def _narrow(samples: np.ndarray) -> np.ndarray:
    """300-3400 Hz, then the steps of G.711."""
    spectrum = np.fft.rfft(samples)
    hertz = np.fft.rfftfreq(len(samples), 1 / 8000)
    spectrum[(hertz < 300) | (hertz > 3400)] = 0
    narrow = np.clip(np.fft.irfft(spectrum, len(samples)), -1, 1)
    curve = np.sign(narrow) * np.log1p(255 * np.abs(narrow)) / np.log(256)
    curve = np.round(curve * 127) / 127
    return np.sign(curve) * (256 ** np.abs(curve) - 1) / 255


@dataclass
class Caller:
    speech: OurSpeech
    line: str
    seed: int
    television: np.ndarray
    waits: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._random = random.Random(self.seed)  # noqa: S311 not a secret

    def say(self, text: str, hint: str | None, *, yes_or_no: bool) -> str:
        """What the line writes down of it."""
        speed, noise, decibel = LINES[self.line]
        voice = np.frombuffer(self.speech.speak(Say(text)), "<i2").astype(np.float32) / 32768
        voice = resample(voice, round(8000 * speed), 8000)  # slower and lower together
        voice *= 0.1 / max(1e-6, float(np.sqrt(np.mean(voice**2))))
        sound = np.concatenate([np.zeros(8000), voice, np.zeros(16000)])
        if noise is not None:
            start = self._random.randrange(len(self.television) - len(sound))
            other = (
                self.television[start : start + len(sound)]
                if noise == "voices"
                else np.random.default_rng(self._random.randrange(10**6)).normal(size=len(sound))
            )
            level = float(np.sqrt(np.mean(other**2)))
            sound = sound + other * (0.1 / 10 ** (decibel / 20) / level)
        heard = self._ear((_narrow(sound) * 32767).astype("<i2").tobytes())
        if not heard:
            return ""
        started = time.perf_counter()
        if yes_or_no:
            words = self.speech.listen_yes_or_no(heard)
        else:
            words = self.speech.listen(heard, hint)
        self.waits.append(time.perf_counter() - started)
        return words

    def _ear(self, sound: bytes) -> bytes:
        ear = Ear(Pace())
        # Noise goes on after the answer: repeat the end until the ear decides.
        frames = [sound[at : at + FRAME_BYTES] for at in range(0, len(sound), FRAME_BYTES)]
        for frame in itertools.chain(frames, itertools.cycle(frames[-60:-10])):
            if (heard := ear.hear(frame)) is not None:
                return heard
        raise AssertionError

    def yes_or_no(self, yes: bool, *, again: bool) -> str:
        if again:  # "dica sì oppure no"
            return "Sì" if yes else "No"
        return self._random.choice(YES if yes else NO)


def one_call(caller: Caller, answers: dict[str, tuple[str, str]]) -> dict[str, Any]:
    call = Call(today=TODAY, person_available=True)
    turn, tries, notes = call.start(), Counter[str](), []
    asked: set[str] = set()
    while turn.then is Next.LISTEN:
        question = call._question
        if call._asking_consent:
            said = caller.yes_or_no(True, again=call._failures > 0)
            key = "consent"
        elif call._heard is not None:
            assert question is not None
            right = call._heard == _meaning(question, answers, tries[question.key])
            said, key = caller.yes_or_no(right, again=call._doubts > 0), "yes or no"
        else:
            assert question is not None
            key = question.key
            asked.add(key)
            said = answers[key][min(tries[key], 1)]
            tries[key] += 1
        heard = (
            caller.say(said, call.hint, yes_or_no=call.expects_yes_or_no)
            if said
            else _keys(answers["phone"][0])
        )
        notes.append({"question": key, "said": said, "heard": heard})
        turn = call.hear(heard)
    wrong = [
        key
        for key, value in call._answers.items()
        if value not in [_understood(key, text) for text in answers[key]]
    ]
    return {
        "line": caller.line,
        "finished": turn.then is Next.END and call._consent,
        "questions": len(asked),
        "left_out": len(call._left_out),
        "repeated": sum(count > 1 for count in tries.values()),
        "wrong_accepted": wrong,
        "notes": notes,
    }


def _understood(key: str, text: str) -> Any:
    from app.phone.questionnaire import CARE, CONTACT

    question = next(q for q in (*CONTACT, *CARE) if q.key == key)
    return question.understand(text, TODAY)


def _meaning(question: Any, answers: dict[str, tuple[str, str]], tries: int) -> Any:
    texts = answers[question.key]
    return question.understand(texts[min(tries - 1, 1)] or texts[0], TODAY)


def _keys(number: str) -> str:
    return str(_understood("phone", number)).removeprefix("+39")


def _calls(speech: OurSpeech, repeat: int) -> Iterator[tuple[Caller, dict[str, tuple[str, str]]]]:
    chatter = " ".join(
        ("E adesso le previsioni del tempo per domani.", "Il governo ha approvato il decreto.")
        + ("La squadra ha vinto due a zero.", "Restate con noi dopo la pubblicità.") * 3
    )
    television = np.frombuffer(speech.speak(Say(chatter)), "<i2").astype(np.float32)
    television = np.tile(television, 3)
    seeds = itertools.count()
    for _, line, answers in itertools.product(range(repeat), LINES, CALLERS):
        yield Caller(speech, line, next(seeds), television), answers


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--line", choices=list(LINES), help="only this kind of line")
    parser.add_argument("--at-once", type=int, default=1, help="calls at the same time")
    parser.add_argument("--out", type=Path, help="everything said and heard, as JSON lines")
    options = parser.parse_args()
    for key_answers in CALLERS:  # a mistake in the script is not a mistake of the ear
        for key, texts in key_answers.items():
            assert all(_understood(key, text) is not None for text in texts if text), (key, texts)
    speech = OurSpeech(get_settings())
    calls = [c for c in _calls(speech, options.repeat) if options.line in (None, c[0].line)]
    with ThreadPoolExecutor(options.at_once) as pool:
        results = list(pool.map(lambda pair: one_call(*pair), calls))
    if options.out:
        lines = [json.dumps(result, ensure_ascii=False) for result in results]
        options.out.write_text("\n".join(lines) + "\n")
    for line in LINES:
        if of_line := [r for r in results if r["line"] == line]:
            _report(line, of_line)
    _report("all", results)
    waits = sorted(wait for caller, _ in calls for wait in caller.waits)
    print(
        f"recognition: half within {statistics.median(waits):.2f} s, "
        f"95% within {waits[int(len(waits) * 0.95)]:.2f} s, plus {Pace().pause} s of silence"
    )


def _report(name: str, results: list[dict[str, Any]]) -> None:
    questions = sum(r["questions"] for r in results)
    repeated = sum(r["repeated"] for r in results)
    print(
        f"{name:20} calls finished {sum(r['finished'] for r in results)}/{len(results)}, "
        f"answers repeated {repeated}/{questions} ({repeated / questions:.0%}), "
        f"left to the operator {sum(r['left_out'] for r in results)}, "
        f"wrong accepted {sum(len(r['wrong_accepted']) for r in results)}"
    )


if __name__ == "__main__":
    main()
