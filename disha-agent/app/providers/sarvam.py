"""Sarvam AI provider — speech-to-text and text-to-speech.

Optional cloud enhancement — never required. When SARVAM_API_KEY is empty
this provider is simply absent from the waterfall chain.

Sarvam AI endpoints (as documented by Sarvam):
  STT:  POST {base}/speech-to-text    (multipart file upload, Saaras v4)
  TTS:  POST {base}/text-to-speech    (JSON body: {text, language_code, ...},
                                       response {"audios": [base64, ...]})
Language codes are BCP-47 with region (hi-IN, en-IN, od-IN, ...); this
module normalizes the app's short codes (hi/en/od) to that form.
"""

from __future__ import annotations

import base64

import httpx

from ..config import settings
from .base import BaseProvider, ProviderError

# Languages Sarvam TTS (Bulbul) accepts, as xx-IN codes.
_SARVAM_TTS_LANGUAGES = {"hi", "en", "bn", "gu", "kn", "ml", "mr", "od", "pa", "ta", "te"}

# Human-sounding speakers per language. Shivani is a natural Hindi female voice.
_SARVAM_TTS_SPEAKERS = {
    "en": "Alisha",
    "hi": "Shivani",
    "bn": "Shivani",
    "gu": "Shivani",
    "kn": "Shivani",
    "ml": "Shivani",
    "mr": "Shivani",
    "od": "Shivani",
    "pa": "Shivani",
    "ta": "Shivani",
    "te": "Shivani",
}


def sarvam_speaker_for_language(language: str | None) -> str | None:
    """Return a human-sounding speaker for the given language."""
    if not language:
        return None
    base = language.strip().lower().split("-")[0].split("_")[0]
    return _SARVAM_TTS_SPEAKERS.get(base, "Shivani")


def _ssml_for_hindi(text: str) -> str:
    """Wrap Hindi text in SSML with natural pauses for better pronunciation.
    Adds breaks after sentence endings and commas for more natural flow."""
    if not text:
        return text
    # Wrap in speak tag
    result = f"<speak>{text}</speak>"
    # Add pauses after sentence endings (। is Hindi full stop, . is English period)
    result = result.replace("। ", "।<break time='0.8s'/> ")
    result = result.replace("।", "।<break time='0.8s'/>")
    result = result.replace(". ", ".<break time='0.6s'/> ")
    result = result.replace(".", ".<break time='0.6s'/>")
    # Add pauses after commas
    result = result.replace(", ", ",<break time='0.3s'/> ")
    result = result.replace(",", ",<break time='0.3s'/>")
    # Add pauses after question marks and exclamation marks
    result = result.replace("? ", "?<break time='0.6s'/> ")
    result = result.replace("?", "?<break time='0.6s'/>")
    result = result.replace("! ", "!<break time='0.6s'/> ")
    result = result.replace("!", "!<break time='0.6s'/>")
    return result

_AUDIO_MIME_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
    ".webm": "audio/webm",
    ".amr": "audio/amr",
}


def audio_mime_type(filename: str) -> str:
    """Best-effort MIME type for an uploaded audio filename."""
    dot = filename.rfind(".")
    ext = filename[dot:].lower() if dot >= 0 else ""
    return _AUDIO_MIME_TYPES.get(ext, "application/octet-stream")


def sarvam_language_code(language: str | None) -> str | None:
    """Normalize an app language (hi/en/od, or already hi-IN) to Sarvam's
    BCP-47 xx-IN form. Returns None for languages Sarvam does not cover."""
    if not language:
        return None
    base = language.strip().lower().split("-")[0].split("_")[0]
    if base in _SARVAM_TTS_LANGUAGES:
        return f"{base}-IN"
    return None


class SarvamSTTProvider(BaseProvider):
    """Sarvam AI speech-to-text."""

    name = "sarvam_stt"

    def complete(self, system: str, user: str) -> str:
        raise ProviderError("sarvam_stt is a speech provider, not an LLM")

    def __init__(self) -> None:
        if not settings.sarvam_api_key:
            raise ProviderError("Sarvam API key not configured")
        self._key = settings.sarvam_api_key
        self._base = settings.sarvam_stt_url.rstrip("/")
        self._timeout = settings.provider_timeout_s * 2

    def transcribe(self, audio_bytes: bytes, filename: str = "audio.webm", language: str | None = None) -> str:
        """Transcribe audio bytes to text. Returns transcribed text."""
        headers = {"api-subscription-key": self._key}
        # Saaras v4: explicit model + transcribe mode. language_code is
        # omitted (auto-detect) when the app language is not Sarvam-covered.
        data: dict = {"model": "saaras:v4", "mode": "transcribe"}
        language_code = sarvam_language_code(language)
        if language_code:
            data["language_code"] = language_code
        try:
            resp = httpx.post(
                self._base,
                headers=headers,
                files={"file": (filename, audio_bytes, audio_mime_type(filename))},
                data=data,
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"sarvam transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"sarvam STT HTTP {resp.status_code}")
        data = resp.json()
        text = data.get("transcript") or data.get("text") or ""
        if not text or not text.strip():
            raise ProviderError("sarvam returned empty transcript")
        return text.strip()


class SarvamTTSProvider(BaseProvider):
    """Sarvam AI text-to-speech."""

    name = "sarvam_tts"

    def complete(self, system: str, user: str) -> str:
        raise ProviderError("sarvam_tts is a speech provider, not an LLM")

    def __init__(self) -> None:
        if not settings.sarvam_api_key:
            raise ProviderError("Sarvam API key not configured")
        self._key = settings.sarvam_api_key
        self._base = settings.sarvam_tts_url.rstrip("/")
        self._timeout = settings.provider_timeout_s

    def synthesize(self, text: str, language: str = "en", speaker: str | None = None) -> dict:
        """Synthesize text to speech audio. Returns dict with audio_b64.

        Raises ProviderError when Sarvam returns no usable audio so the
        waterfall falls through to the next provider (honest stamps).
        Model/speaker are omitted unless the caller passes a speaker, in
        which case Sarvam's documented API defaults apply (bulbul:v3).
        """
        language_code = sarvam_language_code(language)
        if not language_code:
            raise ProviderError(f"sarvam TTS unsupported language: {language}")
        headers = {
            "api-subscription-key": self._key,
            "Content-Type": "application/json",
        }
        # Apply SSML markup for Hindi text to add natural pauses
        # and make speech sound more human-like.
        speak_text = text
        if language and language.strip().lower().split("-")[0] == "hi":
            speak_text = _ssml_for_hindi(text)
        payload: dict = {
            # REST endpoint accepts at most 2,500 characters.
            "text": speak_text[:2500],
            "language_code": language_code,
        }
        # Use a human-sounding speaker by default for Hindi (Shivani)
        # so the voice sounds natural instead of robotic.
        if not speaker:
            speaker = sarvam_speaker_for_language(language)
        if speaker:
            payload["speaker"] = speaker
        try:
            resp = httpx.post(
                self._base,
                headers=headers,
                json=payload,
                timeout=self._timeout,
            )
        except httpx.HTTPError as exc:
            raise ProviderError(f"sarvam transport error: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"sarvam TTS HTTP {resp.status_code}")
        data = resp.json()
        audios = data.get("audios") if isinstance(data, dict) else None
        audio = None
        if isinstance(audios, list) and audios:
            audio = audios[0]
        if not audio and isinstance(data, dict):
            # Legacy/alternate shapes, kept for compatibility.
            nested = data.get("audio") if isinstance(data.get("audio"), dict) else {}
            audio = (
                data.get("audio_b64")
                or data.get("audio_base64")
                or data.get("base64")
                or nested.get("audio_b64")
            )
        if not audio:
            raise ProviderError("sarvam TTS returned no audio")
        audio = "".join(str(audio).split())
        try:
            base64.b64decode(audio, validate=True)
        except Exception:
            raise ProviderError("sarvam TTS returned invalid base64 audio") from None
        return {"tts_provider": "sarvam_tts", "text": text, "audio_b64": audio, "audio_format": "wav"}
