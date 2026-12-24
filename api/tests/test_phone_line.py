"""The phone line with a pretend switchboard: real sockets, real protocol, no real speech."""

import array
import asyncio
import logging
import math
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import partial

import pytest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from app.phone import line as phone_line
from app.phone.browser import browser_call
from app.phone.line import FRAME_BYTES, Caller, Ear, Line, Pace, person_available
from app.phone.questionnaire import Call, Outcome, Say

FAST = Pace(first_word=1.0, pause=0.1, longest_answer=3, between_keys=0.1, longest_call=20)
NUMBER = "0039000123456"
SILENCE = bytes(FRAME_BYTES)


def tone(seconds: float, loudness: int = 3000) -> bytes:
    count = int(seconds * 8000)
    return array.array(
        "h", [int(loudness * math.sin(n * 2 * math.pi * 300 / 8000)) for n in range(count)]
    ).tobytes()


@dataclass
class ScriptedSpeech:
    """Hears the next line of the script whatever the sound is."""

    script: list[str] = field(default_factory=list)
    said: list[str] = field(default_factory=list)
    heard: list[int] = field(default_factory=list)
    breaks: bool = False

    def listen(self, sound: bytes, hint: str | None = None) -> str:
        if self.breaks:
            raise RuntimeError("Anna, +39 000 123456")
        self.heard.append(len(sound))
        return self.script.pop(0)

    def listen_yes_or_no(self, sound: bytes) -> str:
        return self.listen(sound)

    def speak(self, say: Say) -> bytes:
        self.said.append(say.clip or say.text)
        return tone(0.04)


def call_id(number: str = "", nobody_answered: bool = False) -> bytes:
    first = "1" if nobody_answered else "0"
    return bytes.fromhex(first + "12345678901" + number.rjust(20, "f"))


@dataclass
class Phone:
    """Asterisk's side of one call."""

    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter
    speech: ScriptedSpeech
    ended: bool = False

    def send(self, kind: int, content: bytes = b"") -> None:
        self.writer.write(bytes([kind]) + len(content).to_bytes(2) + content)

    async def wait_for(self, sentence: str, times: int = 1) -> None:
        async with asyncio.timeout(5):
            while self.speech.said.count(sentence) < times:
                await asyncio.sleep(0.005)
            await asyncio.sleep(0.1)  # said in full, and the line is listening

    def talk(self, seconds: float = 0.2) -> None:
        for frame in (tone(seconds), SILENCE * 8):
            for at in range(0, len(frame), FRAME_BYTES):
                self.send(0x10, frame[at : at + FRAME_BYTES])

    def press(self, keys: str) -> None:
        for key in keys:
            self.send(0x03, key.encode())

    async def until_the_end(self) -> int:
        """Counts the sound received. The line must close by itself."""
        frames = 0
        async with asyncio.timeout(10):
            while True:
                try:
                    kind, high, low = await self.reader.readexactly(3)
                except asyncio.IncompleteReadError:
                    return frames
                await self.reader.readexactly(high * 256 + low)
                if kind == 0x00:
                    self.ended = True
                frames += kind == 0x10


@dataclass
class Setting:
    line: Line
    speech: ScriptedSpeech
    kept: list[Call]
    dial: Callable[[bytes], Awaitable[Phone]]
    next_step: Callable[[bytes], Awaitable[str]]
    audio_port: int


def with_line(
    scenario: Callable[[Setting], Awaitable[None]],
    *,
    script: list[str] | None = None,
    person: bool = False,
    max_calls: int = 2,
    pace: Pace = FAST,
) -> None:
    async def run() -> None:
        speech, kept = ScriptedSpeech(script or []), []

        def keep(call: Call) -> Outcome:
            kept.append(call)
            return call.outcome

        line = Line(
            speech,
            max_calls=max_calls,
            person=lambda: person,
            today=lambda: date(2026, 12, 23),
            keep=keep,
            pace=pace,
        )
        audio = await asyncio.start_server(line.take_call, "127.0.0.1", 0)
        agi = await asyncio.start_server(line.say_next, "127.0.0.1", 0)

        async def dial(packed: bytes) -> Phone:
            phone = Phone(
                *await asyncio.open_connection(*audio.sockets[0].getsockname()), speech=speech
            )
            phone.send(0x01, packed)
            return phone

        async def next_step(packed: bytes) -> str:
            reader, writer = await asyncio.open_connection(*agi.sockets[0].getsockname())
            dashed = str(uuid.UUID(bytes=packed))
            writer.write(f"agi_network: yes\nagi_arg_1: {dashed}\n\n".encode())
            answer = (await reader.readline()).decode().strip()
            writer.write(b"200 result=1\n")
            writer.close()
            return answer

        async with audio, agi:
            port = audio.sockets[0].getsockname()[1]
            await scenario(Setting(line, speech, kept, dial, next_step, port))
            async with asyncio.timeout(5):
                while line._calls:
                    await asyncio.sleep(0.01)

    asyncio.run(run())


def test_a_whole_call_by_voice() -> None:
    """The caller's number is known, so only the name is asked before the consent."""

    async def scenario(s: Setting) -> None:
        phone = await s.dial(call_id(NUMBER))
        for sentence in ("requester_first_name", "right", "consent"):
            await phone.wait_for(sentence)
            phone.talk()
        await phone.until_the_end()
        assert phone.ended
        assert s.speech.said[0] == "welcome"
        assert "Lei si chiama Anna." in s.speech.said
        assert s.speech.said[-1] == "no_consent"
        assert (s.kept[0].first_name, s.kept[0].phone) == ("Anna", "+39000123456")
        assert s.kept[0].outcome is Outcome.CALLBACK
        assert await s.next_step(call_id(NUMBER)) == 'SET VARIABLE NEXT "end"'

    with_line(scenario, script=["mi chiamo anna", "sì", "no grazie"])


def test_a_pause_does_not_cut_the_answer_and_a_finished_one_is_not_heard_twice() -> None:
    async def scenario(s: Setting) -> None:
        phone = await s.dial(call_id(NUMBER))
        await phone.wait_for("requester_first_name")
        for part in (tone(0.2), SILENCE * 25, tone(0.2), SILENCE * 60):
            for at in range(0, len(part), FRAME_BYTES):
                phone.send(0x10, part[at : at + FRAME_BYTES])
            await asyncio.sleep(0.05)
        await phone.wait_for("right")
        assert "Lei si chiama Anna." in s.speech.said
        early, whole = s.speech.heard  # at the pause, then everything: no third time
        assert whole > early * 1.5
        phone.send(0x00)

    with_line(scenario, script=["An", "Anna"], pace=Pace())


def test_keys_give_the_number_and_the_yes() -> None:
    async def scenario(s: Setting) -> None:
        phone = await s.dial(call_id())
        await phone.wait_for("requester_first_name")
        phone.talk()
        await phone.wait_for("right")
        phone.press("1")
        await phone.wait_for("phone")
        phone.press("000123456#")
        await phone.wait_for("right", 2)
        phone.press("1")
        await phone.wait_for("consent")
        phone.press("2")
        await phone.until_the_end()
        assert s.kept[0].phone == "+39000123456"

    with_line(scenario, script=["Anna"], pace=Pace(first_word=5, pause=0.1, between_keys=60))


def test_a_key_interrupts_the_sentence_and_zero_reaches_a_person() -> None:
    async def scenario(s: Setting) -> None:
        s.speech.speak = lambda say: (
            s.speech.said.append(say.clip)
            or tone(  # type: ignore
                0.04 if say.clip == "person" else 30
            )
        )
        phone = await s.dial(call_id(NUMBER))
        await phone.wait_for("welcome")
        phone.press("0")
        frames = await phone.until_the_end()
        assert frames < 100  # two seconds, not thirty
        assert s.speech.said[-1] == "person"
        assert await s.next_step(call_id(NUMBER)) == 'SET VARIABLE NEXT "person"'
        assert await s.next_step(call_id(NUMBER)) == 'SET VARIABLE NEXT "end"'  # only once

    with_line(scenario, person=True)


def test_keys_pressed_while_thinking_do_not_confirm_an_answer_never_heard() -> None:
    async def scenario(s: Setting) -> None:
        def slow(sound: bytes, hint: str | None = None) -> str:
            phone.press("1")
            time.sleep(0.2)
            return "Anna"

        phone = await s.dial(call_id(NUMBER))
        s.speech.listen = slow  # type: ignore[method-assign]
        await phone.wait_for("requester_first_name")
        phone.talk()
        await phone.wait_for("right")
        await asyncio.sleep(0.1)
        assert "consent" not in s.speech.said
        phone.send(0x00)

    with_line(scenario)


def test_what_was_confirmed_survives_a_dropped_line() -> None:
    async def scenario(s: Setting) -> None:
        phone = await s.dial(call_id(NUMBER))
        await phone.wait_for("requester_first_name")
        phone.talk()
        await phone.wait_for("right")
        phone.talk()
        await phone.wait_for("consent")
        phone.writer.close()
        while not s.kept:
            await asyncio.sleep(0.01)
        assert s.kept[0].first_name == "Anna"

    with_line(scenario, script=["Anna", "sì"])


def test_silence_twice_ends_with_a_call_back() -> None:
    async def scenario(s: Setting) -> None:
        phone = await s.dial(call_id(NUMBER))
        await phone.until_the_end()  # not one frame from the caller, as phones that save data do
        assert s.speech.said[-1] == "will_call"
        assert s.speech.heard == []  # silence is not sent to the recognition

    with_line(scenario, pace=Pace(first_word=0.3))


def test_too_many_calls_at_once() -> None:
    async def scenario(s: Setting) -> None:
        first = await s.dial(call_id())
        await first.wait_for("requester_first_name")
        known, unknown = await s.dial(call_id(NUMBER)), await s.dial(call_id())
        await asyncio.gather(known.until_the_end(), unknown.until_the_end())
        assert {"will_call", "busy"} <= set(s.speech.said)
        assert sorted(call.outcome.value for call in s.kept) == ["callback", "nothing"]
        first.writer.close()

    with_line(scenario, max_calls=1)


def test_operators_who_do_not_answer() -> None:
    async def scenario(s: Setting) -> None:
        phone = await s.dial(call_id(NUMBER, nobody_answered=True))
        await phone.until_the_end()
        assert s.speech.said == ["nobody", "will_call"]
        assert s.kept[0].outcome is Outcome.CALLBACK

    with_line(scenario, person=True)


def test_a_failure_passes_the_call_to_a_person_and_logs_no_words(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    logging.getLogger("phone-line").disabled = False  # Alembic turns off existing loggers

    async def scenario(s: Setting) -> None:
        s.speech.breaks = True
        phone = await s.dial(call_id(NUMBER))
        await phone.wait_for("requester_first_name")
        phone.talk()
        await phone.until_the_end()
        assert await s.next_step(call_id(NUMBER)) == 'SET VARIABLE NEXT "person"'

    with_line(scenario, person=True)
    assert "call broken: RuntimeError" in caplog.text
    assert "call over: broken, kept: callback" in caplog.text
    assert "Anna" not in caplog.text and "123456" not in caplog.text


def test_a_call_cannot_last_forever() -> None:
    async def scenario(s: Setting) -> None:
        phone = await s.dial(call_id(NUMBER))
        await phone.until_the_end()
        assert len(s.kept) == 1

    with_line(scenario, pace=Pace(longest_call=0.3))


def test_a_call_from_the_browser() -> None:
    """The same call through the page of the demo: one WebSocket message for each piece."""

    async def scenario(s: Setting) -> None:
        port = s.audio_port
        async with (
            serve(partial(browser_call, s.line, port), "127.0.0.1", 0) as pages,
            connect(f"ws://127.0.0.1:{next(iter(pages.sockets)).getsockname()[1]}") as page,
        ):
            await page.send(b"\x01" + call_id(NUMBER))  # ignored: the page cannot give a number
            await page.send(b"\x03" + b"0")
            await page.send(b"\x10" + bytes(3202))  # ignored: too long
            pieces = [piece async for piece in page]
        assert pieces[-1] == '{"next": "person"}'
        assert {piece[0] for piece in pieces[:-1]} == {0x10}
        assert s.kept[0].phone is None

    with_line(scenario, person=True)


def test_strangers_on_the_port_are_refused() -> None:
    async def scenario(s: Setting) -> None:
        phone = await s.dial(b"short")
        assert await phone.until_the_end() == 0
        assert s.kept == [] and s.speech.said == []

    with_line(scenario)


def _listen_to(ear: Ear, sound: bytes) -> tuple[bytes | None, float]:
    for at in range(0, len(sound), FRAME_BYTES):
        if (heard := ear.hear(sound[at : at + FRAME_BYTES])) is not None:
            return heard, at / 16000
    return None, len(sound) / 16000


def test_the_ear_waits_for_the_end_of_the_answer() -> None:
    word, short_pause, rest = tone(0.5), bytes(16000 // 2), bytes(16000 * 2)
    heard, at = _listen_to(Ear(Pace()), rest + word + short_pause + word + rest)
    assert heard is not None
    assert heard.count(word[:FRAME_BYTES]) >= 2  # a pause of half a second does not cut it
    assert at == pytest.approx(2 + 1.5 + 0.9, abs=0.05)
    assert len(heard) < len(rest) + len(word) * 2  # the wait before it is not kept


def test_the_ear_gets_used_to_a_noisy_line() -> None:
    noise = tone(12, loudness=240)  # as loud as a television in the room
    assert _listen_to(Ear(Pace()), noise) == (b"", pytest.approx(8, abs=0.05))
    heard, _ = _listen_to(Ear(Pace()), noise[: 16000 * 4] + tone(0.5, 4000) + noise)
    assert heard and len(heard) > len(tone(0.5))


def test_a_click_is_not_an_answer() -> None:
    assert _listen_to(Ear(Pace()), bytes(16000) + tone(0.04, 9000) + bytes(16000 * 9))[0] == b""


def test_the_number_travels_in_the_id_of_the_call() -> None:
    assert Caller.read(call_id(NUMBER)).number == NUMBER
    assert Caller.read(call_id()).number is None
    assert Caller.read(call_id("113")).number is None  # too short to call back
    assert Caller.read(call_id(nobody_answered=True)).nobody_answered


@pytest.mark.parametrize(
    ("hours", "now", "expected"),
    [
        ("", datetime(2026, 12, 23, 10), False),
        ("1-5 09:00-18:00", datetime(2026, 12, 23, 9), True),  # a Wednesday
        ("1-5 09:00-18:00", datetime(2026, 12, 23, 18), False),
        ("1-5 09:00-18:00", datetime(2026, 12, 26, 10), False),
    ],
)
def test_hours_of_the_operators(hours: str, now: datetime, expected: bool) -> None:
    assert person_available(hours, now) is expected


def test_hours_written_wrong_are_refused() -> None:
    with pytest.raises(ValueError, match="PHONE_PERSON_HOURS"):
        person_available("lun-ven 9-18", datetime(2026, 12, 23))


def test_ports_are_the_ones_asterisk_calls() -> None:
    assert (phone_line.AUDIO_PORT, phone_line.NEXT_PORT) == (9092, 4573)
