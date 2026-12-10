"""Conversion des notes vocales par ffmpeg (installé dans deploy/Dockerfile.api).

WhatsApp envoie et attend de l'OGG/Opus ; la reconnaissance du wolof (asr_local) lit du WAV PCM 16 bits 16 kHz mono.
L'audio passe par des tuyaux (stdin/stdout) : rien n'est écrit sur le disque, rien n'est conservé.
"""

import shutil
import subprocess

DELAI_S = 20
DUREE_MAX_S = 30  # même plafond que la reconnaissance (asr_local.DUREE_MAX_S)


class AudioIllisible(ValueError):
    pass


def disponible() -> bool:
    return shutil.which("ffmpeg") is not None


def _ffmpeg(octets: bytes, sortie: list[str]) -> bytes:
    commande = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", "pipe:0", "-t", str(DUREE_MAX_S),
                "-vn", "-ac", "1", *sortie, "pipe:1"]
    try:
        fini = subprocess.run(commande, input=octets, capture_output=True, timeout=DELAI_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioIllisible(type(exc).__name__) from exc
    if fini.returncode != 0 or not fini.stdout:
        raise AudioIllisible("conversion impossible")
    return fini.stdout


def vers_wav(octets: bytes) -> bytes:
    """Note vocale WhatsApp (OGG/Opus) → WAV PCM 16 bits, 16 kHz, mono."""
    return _ffmpeg(octets, ["-ar", "16000", "-acodec", "pcm_s16le", "-f", "wav"])


def vers_ogg(octets: bytes) -> bytes:
    """Voix wolof produite (WAV ou MP3) → OGG/Opus, le format des notes vocales WhatsApp."""
    return _ffmpeg(octets, ["-ar", "48000", "-c:a", "libopus", "-b:a", "24k", "-f", "ogg"])
