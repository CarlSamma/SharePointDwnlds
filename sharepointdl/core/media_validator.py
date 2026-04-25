"""Validazione media con ffprobe."""
import json
import subprocess
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

from config import config

logger = logging.getLogger(__name__)


@dataclass
class AudioValidationResult:
    """Risultato validazione audio."""
    has_audio: bool
    codec: Optional[str]
    audio_tracks: int
    duration: Optional[float]
    file_size: int
    error: Optional[str] = None


@dataclass
class MediaValidationResult:
    """Risultato validazione media completo."""
    file_exists: bool
    has_valid_size: bool
    audio_validation: Optional[AudioValidationResult]
    duration_plausible: bool = True


def validate_media_audio(
    file_path: str,
    ffprobe_path: str,
    expected_duration: Optional[float] = None
) -> AudioValidationResult:
    """
    Valida che il file contenga una traccia audio valida.
    
    Args:
        file_path: Percorso al file da validare
        ffprobe_path: Percorso a ffprobe
        expected_duration: Durata attesa (opzionale)
        
    Returns:
        AudioValidationResult con esito validazione
    """
    path = Path(file_path)
    
    # Verifica esistenza file
    if not path.exists():
        return AudioValidationResult(
            has_audio=False,
            codec=None,
            audio_tracks=0,
            duration=None,
            file_size=0,
            error="File non trovato"
        )
    
    file_size = path.stat().st_size
    
    # Verifica dimensione minima
    if file_size < config.MIN_FILE_SIZE:
        return AudioValidationResult(
            has_audio=False,
            codec=None,
            audio_tracks=0,
            duration=None,
            file_size=file_size,
            error=f"File troppo piccolo ({file_size} bytes)"
        )
    
    # Esegui ffprobe
    cmd = [
        ffprobe_path,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        file_path
    ]
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode != 0:
            return AudioValidationResult(
                has_audio=False,
                codec=None,
                audio_tracks=0,
                duration=None,
                file_size=file_size,
                error=f"ffprobe fallito: {result.stderr[:200]}"
            )
        
        # Parse output JSON
        data = json.loads(result.stdout)
        
        # Estrai durata
        duration = None
        format_data = data.get('format', {})
        if format_data:
            duration_str = format_data.get('duration')
            if duration_str:
                duration = float(duration_str)
        
        # Cerca tracce audio
        streams = data.get('streams', [])
        audio_streams = [
            s for s in streams 
            if s.get('codec_type') == 'audio'
        ]
        
        audio_tracks = len(audio_streams)
        
        # Estrai info codec audio
        codec = None
        if audio_streams:
            first_audio = audio_streams[0]
            codec = first_audio.get('codec_name')
        
        has_audio = audio_tracks > 0
        
        logger.info(
            f"Validazione audio: has_audio={has_audio}, "
            f"tracks={audio_tracks}, codec={codec}, "
            f"duration={duration}, size={file_size}"
        )
        
        return AudioValidationResult(
            has_audio=has_audio,
            codec=codec,
            audio_tracks=audio_tracks,
            duration=duration,
            file_size=file_size
        )
        
    except json.JSONDecodeError:
        return AudioValidationResult(
            has_audio=False,
            codec=None,
            audio_tracks=0,
            duration=None,
            file_size=file_size,
            error="Impossibile parsare output ffprobe"
        )
    except Exception as e:
        return AudioValidationResult(
            has_audio=False,
            codec=None,
            audio_tracks=0,
            duration=None,
            file_size=file_size,
            error=f"Errore validazione: {str(e)}"
        )


def validate_media_complete(
    file_path: str,
    ffprobe_path: str,
    expected_duration: Optional[float] = None
) -> MediaValidationResult:
    """
    Validazione completa del file media scaricato.
    
    Args:
        file_path: Percorso al file
        ffprobe_path: Percorso a ffprobe
        expected_duration: Durata attesa (opzionale)
        
    Returns:
        MediaValidationResult completo
    """
    path = Path(file_path)
    
    # Verifica esistenza
    file_exists = path.exists()
    
    if not file_exists:
        return MediaValidationResult(
            file_exists=False,
            has_valid_size=False,
            audio_validation=None
        )
    
    # Validazione audio
    audio_result = validate_media_audio(
        file_path, 
        ffprobe_path, 
        expected_duration
    )
    
    # Verifica dimensione
    has_valid_size = path.stat().st_size >= config.MIN_FILE_SIZE
    
    # Verifica durata plausibile
    duration_plausible = True
    if expected_duration and audio_result.duration:
        # La durata non deve differire più del 20%
        diff_ratio = abs(audio_result.duration - expected_duration) / expected_duration
        duration_plausible = diff_ratio < 0.2
    
    return MediaValidationResult(
        file_exists=file_exists,
        has_valid_size=has_valid_size,
        audio_validation=audio_result,
        duration_plausible=duration_plausible
    )


def validate_audio_safe(
    file_path: str,
    ffprobe_path: Optional[str]
) -> tuple[bool, str]:
    """
    Wrapper sicuro per validazione audio.
    
    Args:
        file_path: Percorso al file
        ffprobe_path: Percorso a ffprobe (può essere None)
        
    Returns:
        Tupla (ha_audio, messaggio)
    """
    if not ffprobe_path:
        logger.warning("ffprobe non disponibile, skip validazione audio")
        return True, "ffprobe non disponibile - validazione audio saltata"
    
    result = validate_media_audio(file_path, ffprobe_path)
    
    if not result.file_exists:
        return False, "File non trovato"
    
    if result.error:
        return False, result.error
    
    if not result.has_audio:
        return False, "File senza traccia audio"
    
    return True, f"Audio valido: {result.codec}, {result.audio_tracks} tracce"
