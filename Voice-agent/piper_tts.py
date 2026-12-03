
import asyncio
import logging
import time
import uuid
from pathlib import Path
from piper import PiperVoice
from livekit.agents import tts
from livekit.agents.types import APIConnectOptions, DEFAULT_API_CONNECT_OPTIONS


logger = logging.getLogger("nova.piper")

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "models" / "piper" / "en_GB-alba-medium.onnx"
CONFIG_PATH = BASE_DIR / "models" / "piper" / "en_GB-alba-medium.onnx.json"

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
    def __init__(self):
        self.voice = PiperVoice.load(
            str(MODEL_PATH),
            config_path=str(CONFIG_PATH),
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

    @property
    def model(self):
        return "en_GB-alba-medium"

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
            "Piper Streaming | First chunk: %.3fs | "
            "Generation: %.3fs | Speech: %.3fs | "
            "Pause: %dms | Chunks: %d | RTF: %.2fx",
            first_chunk_time or 0,
            generation_time,
            speech_duration,
            pause_ms,
            chunk_count,
            rtf,
        )
