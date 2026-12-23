"""Ears and voice of the phone line: faster-whisper listens, a recorded person or Piper speaks.

Everything runs on our own server: no sound and no text leave it (ADR 0011).
"""

import io
import logging
import wave
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import pad_or_trim
from faster_whisper.tokenizer import Tokenizer
from numpy.typing import NDArray

from app.config import Settings
from app.phone import understand
from app.phone.questionnaire import Say, fixed_sentences

log = logging.getLogger("phone-line")

PHONE_RATE = 8000
_WHISPER_RATE = 16000

# The way the model writes the beginning of each answer.
_YES_SPELLINGS = (" Sì", " sì", " Si", " si", " Sí", " SI", "Sì")
_NO_SPELLINGS = (" No", " no", " NO", "No")


def resample(samples: NDArray[np.float32], rate: int, wanted: int) -> NDArray[np.float32]:
    """Through the frequencies: what the lower rate cannot hold is cut, not folded back."""
    if rate == wanted or not len(samples):
        return samples
    length = round(len(samples) * wanted / rate)
    spectrum = np.fft.rfft(samples)
    kept = np.zeros(length // 2 + 1, dtype=spectrum.dtype)
    both = min(len(kept), len(spectrum))
    kept[:both] = spectrum[:both]
    result = np.fft.irfft(kept, length) * (length / len(samples))
    return np.asarray(result, dtype=np.float32)


def from_phone(sound: bytes) -> NDArray[np.float32]:
    return np.frombuffer(sound, "<i2").astype(np.float32) / np.float32(32768)


def for_phone(wav: bytes) -> bytes:
    """Any 16 bit WAV as the sound of a phone call."""
    with wave.open(io.BytesIO(wav)) as file:
        if file.getsampwidth() != 2:
            raise ValueError("only 16 bit sound")
        samples = np.frombuffer(file.readframes(file.getnframes()), "<i2").astype(np.float32)
        if file.getnchannels() > 1:
            samples = samples.reshape(-1, file.getnchannels()).mean(axis=1)
        samples = resample(samples, file.getframerate(), PHONE_RATE)
    return np.clip(np.rint(samples), -32768, 32767).astype("<i2").tobytes()


class OurSpeech:
    def __init__(self, settings: Settings) -> None:
        self._model = WhisperModel(
            settings.phone_speech_model,
            device="cpu",
            compute_type="int8",
            num_workers=settings.phone_max_calls,
        )
        self._tokens = Tokenizer(self._model.hf_tokenizer, True, task="transcribe", language="it")
        self._yes, self._no = (
            sorted({self._tokens.encode(word)[0] for word in spellings})
            for spellings in (_YES_SPELLINGS, _NO_SPELLINGS)
        )
        self._voice = httpx.Client(timeout=10)
        self._voice_url = settings.phone_voice_url.rstrip("/")
        self._clips = _recorded(settings.phone_clips_dir)
        missing = [say for say in fixed_sentences() if say.clip not in self._clips]
        if not self._voice_url:
            raise RuntimeError("PHONE_VOICE_URL is needed: answers are repeated to the caller")
        log.info("sentences recorded: %d, spoken by Piper: %d", len(self._clips), len(missing))
        # The same text always sounds the same. Only fixed sentences: answers are not remembered.
        self._fixed = lru_cache(maxsize=None)(self._synthesize)

    def listen(self, sound: bytes, hint: str | None = None) -> str:
        segments, _ = self._model.transcribe(
            resample(from_phone(sound), PHONE_RATE, _WHISPER_RATE),
            language="it",
            initial_prompt=hint,
            beam_size=5,
            condition_on_previous_text=False,
            without_timestamps=True,
            temperature=0,  # one try: a doubtful answer is asked again, it is quicker
            max_new_tokens=60,
            vad_filter=True,  # with only noise in it Whisper invents words
            vad_parameters={"threshold": 0.3, "speech_pad_ms": 300},  # or a short "sì" is lost
        )
        return " ".join(part.text.strip() for part in segments if part.no_speech_prob < 0.8)

    def listen_yes_or_no(self, sound: bytes) -> str:
        """One syllable is little for Whisper: a short "no" was written down as "Sì". So the words
        count together with how likely the model finds each of the two answers."""
        features = self._model.feature_extractor(
            resample(from_phone(sound), PHONE_RATE, _WHISPER_RATE)
        )
        encoded = self._model.encode(pad_or_trim(features))
        hint = self._tokens.encode(" No. Sì.")
        prompt = self._model.get_prompt(self._tokens, hint, without_timestamps=True)
        answer = self._model.model.generate(
            encoded,
            [prompt],
            beam_size=1,  # with more CTranslate2 gives no scores
            max_length=len(prompt) + 30,
            return_logits_vocab=True,
        )[0]
        scores = np.asarray(answer.logits[0][0]).astype(np.float64).ravel()
        scores -= np.logaddexp.reduce(scores)
        yes, no = (float(np.logaddexp.reduce(scores[i])) for i in (self._yes, self._no))
        text = self._tokens.decode(answer.sequences_ids[0]).strip()
        return understand.settled_yes_or_no(text, yes, no)

    def speak(self, say: Say) -> bytes:
        if say.clip is None:
            return self._synthesize(say.text)
        return self._clips.get(say.clip) or self._fixed(say.text)

    def _synthesize(self, text: str) -> bytes:
        response = self._voice.post(f"{self._voice_url}/synthesize", json={"text": text})
        response.raise_for_status()
        return for_phone(response.content)


def _recorded(folder: str) -> dict[str, bytes]:
    if not folder:
        return {}
    names = {say.clip for say in fixed_sentences()}
    files = {path.stem: path for path in Path(folder).glob("*.wav")}
    if unknown := sorted(files.keys() - names):
        raise ValueError(f"recordings with a name nobody uses: {', '.join(unknown)}")
    return {name: for_phone(path.read_bytes()) for name, path in files.items()}
