
import asyncio
import logging
import time
import uuid
from pathlib import Path

from piper import PiperVoice
from livekit.agents import tts
from livekit.agents.types import (
    APIConnectOptions,
    DEFAULT_API_CONNECT_OPTIONS,
)


logger = logging.getLogger("livo.piper")

BASE_DIR = Path(__file__).resolve().parent

DEFAULT_MODEL_NAME = "en_GB-alba-medium"

LANGUAGE_MODELS = {
    "en": "en_GB-alba-medium",
    "ta": "ta_IN-rasa_female-medium",
    "ml": "ml_IN-meera-medium",
}


# Natural pauses between spoken segments
PAUSE_MS = {
    ".": 200,
    "?": 260,
    "!": 260,
    "…": 300,
    ",": 100,
    ";": 150,
    ":": 150,
}


def next_audio_chunk(iterator):
    """Get the next Piper chunk without blocking the event loop."""
    try:
        return next(iterator)
    except StopIteration:
        return None


def get_pause_ms(text: str) -> int:
    """Determine a natural pause from the ending punctuation."""
    cleaned = text.rstrip().rstrip('"\'”’)]}').rstrip()

    if not cleaned:
        return 0

    ending = cleaned[-1]
    return PAUSE_MS.get(ending, 0)


class PiperTTS(tts.TTS):
    """A single local Piper voice."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME):
        model_dir = BASE_DIR / "models" / "piper"

        model_path = model_dir / f"{model_name}.onnx"
        config_path = model_dir / f"{model_name}.onnx.json"

        if not model_path.exists():
            raise FileNotFoundError(
                f"Piper voice model not found: {model_path}"
            )

        if not config_path.exists():
            raise FileNotFoundError(
                f"Piper voice config not found: {config_path}"
            )

        self._model_name = model_name

        self.voice = PiperVoice.load(
            str(model_path),
            config_path=str(config_path),
        )

        sample_rate = self.voice.config.sample_rate

        super().__init__(
            capabilities=tts.TTSCapabilities(
                streaming=False,
                aligned_transcript=False,
            ),
            sample_rate=sample_rate,
            num_channels=1,
        )

        logger.info("Loaded Piper voice: %s", model_name)

    @property
    def model(self):
        return self._model_name

    @property
    def provider(self):
        return "piper-local"

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> tts.ChunkedStream:
        return PiperChunkedStream(
            tts=self,
            input_text=text,
            conn_options=conn_options,
        )


class MultilingualPiperTTS(tts.TTS):
    """
    Routes speech to the appropriate local Piper voice.

    Supported languages:
    - English: en_GB-alba-medium
    - Tamil: ta_IN-rasa_female-medium
    - Malayalam: ml_IN-meera-medium
    """

    def __init__(self, default_language: str = "en"):

        self._voices = {
            language: PiperTTS(model_name=model_name)
            for language, model_name in LANGUAGE_MODELS.items()
        }

        self._language = self._normalize_language(default_language)

        sample_rates = {
            voice.sample_rate
            for voice in self._voices.values()
        }

        if len(sample_rates) != 1:
            raise ValueError(
                "All multilingual Piper voices must use the same sample rate."
            )

        sample_rate = next(iter(sample_rates))

        super().__init__(
            capabilities=tts.TTSCapabilities(
                streaming=False,
                aligned_transcript=False,
            ),
            sample_rate=sample_rate,
            num_channels=1,
        )

        logger.info(
            "Multilingual Piper initialized. Default language: %s",
            self._language,
        )

    @staticmethod
    def _normalize_language(language: str) -> str:

        language = (language or "en").lower().replace("_", "-")
        language_code = language.split("-")[0]

        if language_code in LANGUAGE_MODELS:
            return language_code

        return "en"

    def set_language(self, language: str):
        """Change the voice used for subsequent synthesis."""

        language = self._normalize_language(language)

        if language != self._language:
            self._language = language

            logger.info(
                "Piper voice switched to: %s (%s)",
                language,
                self._voices[language].model,
            )

    @property
    def language(self):
        return self._language

    @property
    def model(self):
        return self._voices[self._language].model

    @property
    def provider(self):
        return "piper-local-multilingual"

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> tts.ChunkedStream:
        """Delegate synthesis to the currently selected Piper voice."""

        selected_voice = self._voices[self._language]

        return selected_voice.synthesize(
            text,
            conn_options=conn_options,
        )


class PiperChunkedStream(tts.ChunkedStream):

    async def _run(self, output_emitter: tts.AudioEmitter):

        voice = self._tts.voice

        start_time = time.perf_counter()
        first_chunk_time = None
        total_audio_bytes = 0
        chunk_count = 0

        output_emitter.initialize(
            request_id=str(uuid.uuid4()),
            sample_rate=self._tts.sample_rate,
            num_channels=self._tts.num_channels,
            mime_type="audio/pcm",
            stream=False,
        )

        audio_iterator = iter(voice.synthesize(self._input_text))

        while True:
            chunk = await asyncio.to_thread(
                next_audio_chunk,
                audio_iterator,
            )

            if chunk is None:
                break

            if first_chunk_time is None:
                first_chunk_time = time.perf_counter() - start_time

            audio_bytes = chunk.audio_int16_bytes

            output_emitter.push(audio_bytes)

            total_audio_bytes += len(audio_bytes)
            chunk_count += 1

        # Add natural silence based on ending punctuation.
        pause_ms = get_pause_ms(self._input_text)

        if pause_ms > 0:
            silence_samples = int(
                self._tts.sample_rate * pause_ms / 1000
            )

            silence_bytes = bytes(
                silence_samples * self._tts.num_channels * 2
            )

            output_emitter.push(silence_bytes)

        output_emitter.flush()

        generation_time = time.perf_counter() - start_time

        speech_duration = (
            total_audio_bytes
            / (self._tts.sample_rate * self._tts.num_channels * 2)
        )

        rtf = (
            generation_time / speech_duration
            if speech_duration > 0
            else 0
        )

        logger.info(
            "Piper | First chunk: %.3fs | "
            "Generation: %.3fs | Speech: %.3fs | "
            "Pause: %dms | Chunks: %d | RTF: %.2fx",
            first_chunk_time or 0,
            generation_time,
            speech_duration,
            pause_ms,
            chunk_count,
            rtf,
        )
