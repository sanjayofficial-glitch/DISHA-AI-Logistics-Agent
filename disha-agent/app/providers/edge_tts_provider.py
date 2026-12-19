"""Free human-neural TTS via Microsoft Edge speech service (edge-tts).

Why this exists: without Sarvam/Gnani API keys the TTS waterfall had
nothing between "no provider" and the browser's robotic device voice.
Edge neural voices (hi-IN-SwaraNeural, en-IN-NeerjaNeural) sound like a
real Indian woman speaking and need no API key. Sarvam remains primary
when its key is configured; this is the human-sounding fallback.
"""
from __future__ import annotations

import asyncio
import base64
import importlib.util
import threading

from .base import ProviderError

# Female Indian neural voices. Odia has no Edge voice; Hindi Swara is the
# closest natural fallback for Odia text.
_EDGE_VOICES = {
    "hi": "hi-IN-SwaraNeural",
    "od": "hi-IN-SwaraNeural",
    "en": "en-IN-NeerjaNeural",
}


class EdgeTTSProvider:
    name = "edge_tts"

    def __init__(self):
        if importlib.util.find_spec("edge_tts") is None:
            raise ProviderError("edge-tts package not installed")

    async def _collect(self, text: str, voice: str) -> bytes:
        import edge_tts

        communicate = edge_tts.Communicate(text, voice)
        audio = bytearray()
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                audio.extend(chunk["data"])
        return bytes(audio)

    def _synth_sync(self, text: str, voice: str) -> bytes:
        # Run the coroutine on a dedicated thread so this works both from
        # sync callers and from inside a running event loop thread.
        box: dict = {}

        def run() -> None:
            try:
                box["audio"] = asyncio.run(self._collect(text, voice))
            except Exception as exc:  # surfaced as ProviderError below
                box["error"] = exc

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(timeout=25)
        if "error" in box:
            raise ProviderError(f"edge_tts failed: {box['error'].__class__.__name__}") from box["error"]
        audio = box.get("audio") or b""
        if not audio:
            raise ProviderError("edge_tts returned no audio")
        return audio

    def synthesize(self, text: str, language: str = "en", speaker: str | None = None) -> dict:
        base = str(language or "en").strip().lower().split("-")[0].split("_")[0]
        voice = _EDGE_VOICES.get(base, "en-IN-NeerjaNeural")
        audio = self._synth_sync(text, voice)
        return {
            "tts_provider": self.name,
            "audio_b64": base64.b64encode(audio).decode(),
            "audio_format": "mp3",
            "text": text,
        }
