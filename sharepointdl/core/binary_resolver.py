"""Rilevamento e risoluzione dei binari yt-dlp e ffmpeg."""
import os
import shutil
import subprocess
import logging
from pathlib import Path
from typing import Optional, Tuple
from dataclasses import dataclass

from errors import BinaryNotFoundError, ErrorCode

logger = logging.getLogger(__name__)


@dataclass
class BinaryInfo:
    """Informazioni su un binario trovato."""
    name: str
    path: Optional[str]
    version: Optional[str]
    available: bool


@dataclass
class BinaryResolverResult:
    """Risultato risoluzione binari."""
    ytdlp: BinaryInfo
    ffmpeg: BinaryInfo
    ffprobe: BinaryInfo


def get_binary_version(binary_path: str, arg: str = "--version") -> Optional[str]:
    """
    Ottiene la versione di un binario.
    
    Args:
        binary_path: Percorso al binario
        arg: Argomento per ottenere la versione
        
    Returns:
        Stringa versione o None se non trovata
    """
    try:
        result = subprocess.run(
            [binary_path, arg],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode == 0:
            return result.stdout.strip().split('\n')[0]
    except Exception:
        pass
    return None


def find_binary(name: str, custom_path: Optional[str] = None) -> BinaryInfo:
    """
    Trova un binario nel sistema.
    
    Cerca prima nel path personalizzato, poi nel PATH di sistema.
    
    Args:
        name: Nome del binario (es. 'yt-dlp', 'ffmpeg')
        custom_path: Path personalizzato dove cercare
        
    Returns:
        BinaryInfo con risultato ricerca
    """
    # Cerca prima nel path personalizzato
    if custom_path:
        custom = Path(custom_path)
        
        # Se è un file, usa direttamente
        if custom.is_file():
            version = get_binary_version(str(custom))
            return BinaryInfo(
                name=name,
                path=str(custom),
                version=version,
                available=True
            )
        
        # Altrimenti cerca nella directory
        potential = custom / name
        if custom.name == name or (potential.exists() and not custom.is_dir()):
            potential = custom
        else:
            potential = custom / name
        
        if potential.exists():
            version = get_binary_version(str(potential))
            return BinaryInfo(
                name=name,
                path=str(potential),
                version=version,
                available=True
            )
        
        # Prova con .exe su Windows
        if os.name == 'nt':
            potential_exe = custom / f"{name}.exe"
            if potential_exe.exists():
                version = get_binary_version(str(potential_exe))
                return BinaryInfo(
                    name=name,
                    path=str(potential_exe),
                    version=version,
                    available=True
                )
    
    # Cerca nel PATH di sistema
    system_path = shutil.which(name)
    if system_path:
        version = get_binary_version(system_path)
        return BinaryInfo(
            name=name,
            path=system_path,
            version=version,
            available=True
        )
    
    # Prova con .exe su Windows
    if os.name == 'nt':
        system_path_exe = shutil.which(f"{name}.exe")
        if system_path_exe:
            version = get_binary_version(system_path_exe)
            return BinaryInfo(
                name=name,
                path=system_path_exe,
                version=version,
                available=True
            )
    
    return BinaryInfo(
        name=name,
        path=None,
        version=None,
        available=False
    )


def resolve_binaries(
    ytdlp_path: Optional[str] = None,
    ffmpeg_path: Optional[str] = None
) -> BinaryResolverResult:
    """
    Risolvi i binari necessari per il download.
    
    Args:
        ytdlp_path: Path personalizzato a yt-dlp
        ffmpeg_path: Path personalizzato a ffmpeg
        
    Returns:
        BinaryResolverResult con i binari trovati
        
    Raises:
        BinaryNotFoundError: se yt-dlp non è disponibile
    """
    logger.info("Rilevamento binari...")
    
    # Trova yt-dlp
    ytdlp_info = find_binary("yt-dlp", ytdlp_path)
    
    if not ytdlp_info.available:
        raise BinaryNotFoundError(
            code=ErrorCode.FAILED_YTDLP_NOT_FOUND,
            message="yt-dlp non trovato",
            details=f"Impossibile trovare yt-dlp. Cercato in: {ytdlp_path or 'PATH di sistema'}"
        )
    
    logger.info(f"yt-dlp trovato: {ytdlp_info.path} (versione: {ytdlp_info.version})")
    
    # Trova ffmpeg
    ffmpeg_info = find_binary("ffmpeg", ffmpeg_path)
    
    if not ffmpeg_info.available:
        logger.warning("ffmpeg non trovato - merge audio/video non disponibile")
    else:
        logger.info(f"ffmpeg trovato: {ffmpeg_info.path} (versione: {ffmpeg_info.version})")
    
    # Trova ffprobe (spesso nella stessa directory di ffmpeg)
    ffprobe_info = BinaryInfo(
        name="ffprobe",
        path=None,
        version=None,
        available=False
    )
    
    if ffmpeg_info.available and ffmpeg_info.path:
        # Prova a trovare ffprobe nella stessa directory di ffmpeg
        ffmpeg_dir = Path(ffmpeg_info.path).parent
        ffprobe_candidates = [
            ffmpeg_dir / "ffprobe",
            ffmpeg_dir / "ffprobe.exe",
        ]
        
        for candidate in ffprobe_candidates:
            if candidate.exists():
                version = get_binary_version(str(candidate))
                ffprobe_info = BinaryInfo(
                    name="ffprobe",
                    path=str(candidate),
                    version=version,
                    available=True
                )
                logger.info(f"ffprobe trovato: {ffprobe_info.path}")
                break
    
    if not ffprobe_info.available:
        # Prova a cercare ffprobe nel PATH
        ffprobe_info = find_binary("ffprobe", None)
        if ffprobe_info.available:
            logger.info(f"ffprobe trovato: {ffprobe_info.path}")
    
    return BinaryResolverResult(
        ytdlp=ytdlp_info,
        ffmpeg=ffmpeg_info,
        ffprobe=ffprobe_info
    )


def check_ffmpeg_required(ffmpeg_info: BinaryInfo) -> bool:
    """
    Verifica se FFmpeg è richiesto per il merge.
    
    Args:
        ffmpeg_info: Informazioni su FFmpeg
        
    Returns:
        True se FFmpeg è richiesto e disponibile
    """
    return ffmpeg_info.available


def validate_ffmpeg_for_merge(ffmpeg_info: BinaryInfo) -> Tuple[bool, str]:
    """
    Valida se FFmpeg è disponibile per operazioni di merge.
    
    Args:
        ffmpeg_info: Informazioni su FFmpeg
        
    Returns:
        Tupla (disponibile, messaggio)
    """
    if not ffmpeg_info.available:
        return False, "FFmpeg non disponibile: impossibile fondere audio e video separati."
    
    return True, f"FFmpeg disponibile: {ffmpeg_info.path}"
