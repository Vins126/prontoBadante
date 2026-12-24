"""The phone line: Asterisk hands us the sound of each call, we answer with ours (ADR 0011).

    uv run --group phone python -m app.phone.line

Two small protocols, both on the private network only, never on a public address:
- AudioSocket (`AUDIO_PORT`): the sound both ways, the keys pressed, the end of the call;
- FastAGI (`NEXT_PORT`): when the sound is over Asterisk asks if the call goes to a person.

The sound is never written anywhere. The log says how a call ended, never a number or an answer.
"""

import array
import asyncio
import contextlib
import logging
import math
import re
import signal
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import partial
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.phone import drafts
from app.phone.questionnaire import Call, Next, Outcome, Say, Turn

log = logging.getLogger("phone-line")

AUDIO_PORT = 9092
NEXT_PORT = 4573
ROME = ZoneInfo("Europe/Rome")

# AudioSocket: one byte of kind, two of length, then the content.
_HANGUP, _ID, _KEY, _AUDIO, _ERROR = 0x00, 0x01, 0x03, 0x10, 0xFF

FRAME_SECONDS = 0.02
FRAME_BYTES = 320  # 8000 samples a second, 16 bit
_SILENCE = bytes(FRAME_BYTES)


@dataclass(frozen=True)
class Pace:
    """How long the line waits. Old people take their time: no rush on the first word."""

    first_word: float = 8.0
    pause: float = 0.9  # silence that ends an answer
    head_start: float = 0.4  # silence after which it is already written down, in case it is over
    longest_answer: float = 15.0
    between_keys: float = 2.5
    longest_call: float = 20 * 60.0


class Speech(Protocol):
    def listen(self, sound: bytes, hint: str | None = None) -> str:
        """The words in 8 kHz sound. Empty: none. `hint`: words to expect. Runs in a thread."""

    def listen_yes_or_no(self, sound: bytes) -> str:
        """As `listen`, when the question asks for a yes or a no. Empty also when in doubt."""

    def speak(self, say: Say) -> bytes:
        """8 kHz sound of a sentence. Runs in a thread."""


class Ear:
    """Finds where an answer starts and ends, by loudness over the noise of the line."""

    _BEFORE = 15  # frames kept from before the first loud one: a soft consonant
    _START = 4  # loud frames in a row: a click is shorter
    _AFTER = 15  # frames kept after the last loud one: what follows is only the room
    _BACKGROUND = 0.25  # of the loudest frame: a television behind who speaks is not the answer

    def __init__(self, pace: Pace) -> None:
        self._pace = pace
        self._noise = 100.0
        self._frames: list[bytes] = []
        self._loud = 0
        self._quiet = 0
        self._loudest = 0.0
        self._speaking = False
        self._waited = 0

    def hear(self, frame: bytes) -> bytes | None:
        """The whole answer when it is over, empty if nobody spoke. None: go on listening."""
        loudness = _loudness(frame)
        loud = loudness > max(250.0, 3 * self._noise, self._BACKGROUND * self._loudest)
        if not self._speaking and not loud:
            self._noise += (loudness - self._noise) * 0.05
        self._frames.append(frame)
        self._loud = self._loud + 1 if loud else 0
        self._quiet = 0 if loud else self._quiet + 1
        if not self._speaking:
            self._waited += 1
            if self._loud >= self._START:
                self._speaking = True
                self._loudest = loudness
            else:
                del self._frames[: -self._BEFORE]
                return b"" if self._waited * FRAME_SECONDS >= self._pace.first_word else None
        self._loudest = max(self._loudest, loudness)
        over = self._quiet * FRAME_SECONDS >= self._pace.pause
        if over or len(self._frames) * FRAME_SECONDS >= self._pace.longest_answer:
            return self.said()
        return None

    def said(self) -> bytes:
        return b"".join(self._frames[: len(self._frames) - max(0, self._quiet - self._AFTER)])

    @property
    def perhaps_over(self) -> bool:
        """True for one frame of each pause: what was said until now may be the whole answer."""
        return self._speaking and self._quiet == round(self._pace.head_start / FRAME_SECONDS)


def _loudness(frame: bytes) -> float:
    samples = array.array(
        "h", frame[: len(frame) // 2 * 2]
    )  # little endian, as every server we use
    return math.sqrt(sum(value * value for value in samples) / len(samples)) if samples else 0.0


class HungUp(Exception):
    pass


@dataclass
class Sound:
    """The two directions of one call. We always send something: silence while we think."""

    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter
    pace: Pace
    _to_say: bytes = b""
    _keys: asyncio.Queue[str] = field(default_factory=asyncio.Queue)
    _frames: asyncio.Queue[bytes] | None = None  # None: nobody is listening, the sound is dropped
    _said: asyncio.Event = field(default_factory=asyncio.Event)

    async def receive(self) -> tuple[int, bytes]:
        try:
            head = await self.reader.readexactly(3)
            return head[0], await self.reader.readexactly(int.from_bytes(head[1:]))
        except (asyncio.IncompleteReadError, ConnectionError):
            return _HANGUP, b""

    async def read_forever(self) -> None:
        while True:
            kind, content = await self.receive()
            if kind in (_HANGUP, _ERROR):
                raise HungUp
            if kind == _KEY:
                self._keys.put_nowait(content.decode("ascii", "ignore"))
            elif kind == _AUDIO and self._frames is not None:
                self._frames.put_nowait(content)

    async def write_forever(self) -> None:
        """One frame every 20 ms by the clock: `sleep` alone would drift."""
        due = time.monotonic()
        while True:
            frame, self._to_say = self._to_say[:FRAME_BYTES], self._to_say[FRAME_BYTES:]
            if not self._to_say:
                self._said.set()
            self.writer.write(
                bytes([_AUDIO]) + FRAME_BYTES.to_bytes(2) + frame.ljust(FRAME_BYTES, b"\0")
            )
            try:
                await self.writer.drain()
            except ConnectionError:
                raise HungUp from None
            due = max(due + FRAME_SECONDS, time.monotonic() - 0.2)
            await asyncio.sleep(due - time.monotonic())

    async def say(self, sound: bytes, *, can_interrupt: bool) -> None:
        """Until the end, or until a key: who already knows the question does not wait."""
        if can_interrupt and not self._keys.empty():
            return
        self._said.clear()
        self._to_say = sound
        said = asyncio.create_task(self._said.wait())
        waits: set[asyncio.Task[object]] = {said}
        key = asyncio.create_task(self._keys.get())
        if can_interrupt:
            waits.add(key)
        try:
            await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
        finally:
            said.cancel()
            key.cancel()
        if can_interrupt and key.done() and not key.cancelled():
            self._to_say = b""
            self._keys.put_nowait(key.result())  # the queue was empty: it is still the first

    def forget_keys(self) -> None:
        """Keys pressed while we were thinking are not an answer to what we are about to ask."""
        while not self._keys.empty():
            self._keys.get_nowait()

    async def answer(self, write_down: Callable[[bytes], Awaitable[str]], *, one_key: bool) -> str:
        """The words said, or the keys pressed. Empty: silence.

        `write_down` starts at the first pause, not at the end: whoever has finished waits less."""
        self._frames = asyncio.Queue()
        ear = Ear(self.pace)
        early: tuple[bytes, asyncio.Future[str]] | None = None
        try:
            while True:
                if not self._keys.empty():
                    return await self._pressed(1 if one_key else 20)
                try:
                    frame = await asyncio.wait_for(self._frames.get(), 0.1)
                except TimeoutError:
                    frame = _SILENCE * 5  # some phones send nothing while nobody speaks
                for start in range(0, len(frame), FRAME_BYTES):
                    heard = ear.hear(frame[start : start + FRAME_BYTES])
                    if heard is not None:
                        if early and early[0] == heard:
                            return await early[1]
                        return await write_down(heard) if heard else ""
                    if ear.perhaps_over and (early is None or early[1].done()):
                        said = ear.said()
                        early = said, asyncio.ensure_future(write_down(said))
        finally:
            self._frames = None
            if early:
                early[1].cancel()

    async def _pressed(self, longest: int) -> str:
        pressed = ""
        while len(pressed) < longest:
            try:
                key = await asyncio.wait_for(self._keys.get(), self.pace.between_keys)
            except TimeoutError:
                break
            if key == "#":
                break
            pressed += key
        return pressed


@dataclass(frozen=True)
class Caller:
    """What Asterisk tells about a call, packed in the 32 digits of its id (extensions.conf):
    1 if the operators did not answer, 11 random ones, then the number after a filling of f."""

    id: str
    number: str | None
    nobody_answered: bool

    @classmethod
    def read(cls, content: bytes) -> "Caller":
        packed = content.hex()
        number = re.fullmatch(r"f*(\d{6,})", packed[12:])
        return cls(packed, number[1] if number else None, packed.startswith("1"))


def person_available(hours: str, now: datetime) -> bool:
    """`hours` like "1-5 09:00-18:00". Raises ValueError if written wrong."""
    if not hours:
        return False
    found = re.fullmatch(r"([1-7])-([1-7]) (\d\d:\d\d)-(\d\d:\d\d)", hours.strip())
    if found is None:
        raise ValueError("PHONE_PERSON_HOURS must look like 1-5 09:00-18:00")
    first, last, opening, closing = found.groups()
    return int(first) <= now.isoweekday() <= int(last) and opening <= f"{now:%H:%M}" < closing


def _keep(call: Call) -> Outcome:
    with Session(get_engine()) as session:
        return drafts.keep(session, call)


class Line:
    def __init__(
        self,
        speech: Speech,
        *,
        max_calls: int,
        person: Callable[[], bool],
        today: Callable[[], date],
        keep: Callable[[Call], Outcome] = _keep,
        pace: Pace | None = None,
    ) -> None:
        self._speech = speech
        self._max_calls = max_calls
        self._person = person
        self._today = today
        self._keep = keep
        self._pace = pace or Pace()
        self._calls = 0
        self._to_person: OrderedDict[str, None] = OrderedDict()
        # A few more than the calls: "all lines are busy" must not wait for a recognition.
        self._threads = ThreadPoolExecutor(max_calls + 2, "phone")

    async def _run[T, **P](self, work: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._threads, lambda: work(*args, **kwargs))

    async def take_call(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """One call, from the first sound to the goodbye. The server's callback."""
        sound = Sound(reader, writer, self._pace)
        self._calls += 1
        try:
            kind, content = await asyncio.wait_for(sound.receive(), 5)
            if kind != _ID or len(content) != 16:
                log.warning("a connection that is not a call")
                return
            await self._talk(sound, Caller.read(content))
        except TimeoutError:
            log.warning("a connection that said nothing")
        finally:
            self._calls -= 1
            writer.close()
            with contextlib.suppress(ConnectionError):
                await writer.wait_closed()

    async def _talk(self, sound: Sound, caller: Caller) -> None:
        call = Call(
            today=self._today(),
            person_available=not caller.nobody_answered and self._person(),
            caller=caller.number,
        )
        if self._calls > self._max_calls:
            first = call.no_free_line
        elif caller.nobody_answered:
            first = call.nobody_answered
        else:
            first = call.start
        ending = "dropped"
        both_ways = [
            asyncio.create_task(sound.read_forever()),
            asyncio.create_task(sound.write_forever()),
        ]
        talk = asyncio.create_task(self._questions(sound, call, first()))
        try:
            await asyncio.wait(
                [talk, *both_ways],
                timeout=self._pace.longest_call,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if talk.done():
                ending = talk.result().value
                if talk.result() is Next.PERSON:
                    self._remember(caller.id)
        except Exception as exc:
            # The message could hold what the caller said: only its kind.
            log.error("call broken: %s", type(exc).__name__)
            ending = "broken"
            if not caller.nobody_answered and self._person():
                self._remember(caller.id)
        finally:
            for task in (talk, *both_ways):
                task.cancel()
            await asyncio.gather(talk, *both_ways, return_exceptions=True)
            # Also when the line dropped or broke: what was confirmed is not asked twice.
            try:
                outcome = (await self._run(self._keep, call)).value
            except Exception as exc:
                log.error("result of a call lost: %s", type(exc).__name__)
                outcome = "lost"
            log.info("call over: %s, kept: %s", ending, outcome)
        if ending != "dropped":
            with contextlib.suppress(ConnectionError):
                sound.writer.write(bytes([_HANGUP, 0, 0]))
                await sound.writer.drain()

    async def _questions(self, sound: Sound, call: Call, turn: Turn) -> Next:
        while True:
            sound.forget_keys()
            for say in turn.say:
                spoken = await self._run(self._speech.speak, say)
                await sound.say(spoken, can_interrupt=turn.then is Next.LISTEN)
            if turn.then is not Next.LISTEN:
                await sound.say(_SILENCE * 20, can_interrupt=False)  # the last word gets there
                return turn.then
            write_down = partial(self._write_down, call)
            turn = call.hear(await sound.answer(write_down, one_key=call.expects_yes_or_no))

    async def _write_down(self, call: Call, sound: bytes) -> str:
        if call.expects_yes_or_no:
            return await self._run(self._speech.listen_yes_or_no, sound)
        return await self._run(self._speech.listen, sound, call.hint)

    # -- what comes next ---------------------------------------------------------------

    def _remember(self, call_id: str) -> None:
        self._to_person[call_id] = None
        while len(self._to_person) > 100:  # a caller who hung up meanwhile is never asked for
            self._to_person.popitem(last=False)

    def goes_to_person(self, call_id: str) -> bool:
        """Asked once, when the sound of a call is over."""
        person = call_id in self._to_person
        self._to_person.pop(call_id, None)
        return person

    async def say_next(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """FastAGI: headers up to an empty line, then one command from us and its answer."""
        try:
            async with asyncio.timeout(5):
                call_id = ""
                while line := (await reader.readline()).decode("utf-8", "replace").strip():
                    name, _, value = line.partition(": ")
                    if name == "agi_arg_1":
                        call_id = value.replace("-", "").lower()
                following = "person" if self.goes_to_person(call_id) else "end"
                writer.write(f'SET VARIABLE NEXT "{following}"\n'.encode())
                await writer.drain()
                await reader.readline()
        except (TimeoutError, ConnectionError, ValueError):
            log.warning("the switchboard did not ask what to do next")
        finally:
            writer.close()

    async def serve(self, host: str) -> None:
        """Until cancelled."""
        audio = await asyncio.start_server(self.take_call, host, AUDIO_PORT)
        next_step = await asyncio.start_server(self.say_next, host, NEXT_PORT)
        log.info("phone line ready")
        async with audio, next_step:
            await asyncio.gather(audio.serve_forever(), next_step.serve_forever())


def main() -> None:

    from app.phone.speech import OurSpeech  # needs the packages of the `phone` group

    settings = get_settings()
    hours = settings.phone_person_hours
    person_available(hours, datetime.now(ROME))  # written wrong: say it now, not at the first call
    line = Line(
        OurSpeech(settings),
        max_calls=settings.phone_max_calls,
        person=lambda: person_available(hours, datetime.now(ROME)),
        today=lambda: datetime.now(ROME).date(),
    )
    with contextlib.suppress(asyncio.CancelledError):
        asyncio.run(_until_stopped(line))


async def _until_stopped(line: Line) -> None:
    """`docker compose stop`: the calls under way end, and what they confirmed is kept."""
    from app.phone.browser import serve_pages  # it needs this module

    serving = asyncio.current_task()
    assert serving is not None
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, serving.cancel)
    host = "0.0.0.0"  # noqa: S104 in its container: only the port of the pages can be published
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(line.serve(host))
        if get_settings().phone_browser_calls:
            tasks.create_task(serve_pages(line, host, get_settings().cors_origins))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for chatty in ("httpx", "faster_whisper", "websockets"):  # a line for every sentence
        logging.getLogger(chatty).setLevel(logging.WARNING)
    main()
