"""Pianificazione download con strategia audio-safe."""
import logging
from typing import List, Tuple, Optional
from dataclasses import dataclass, field

from config import config
from core.format_probe import FormatProbeResult, FormatInfo
from core.binary_resolver import BinaryInfo

logger = logging.getLogger(__name__)


@dataclass
class SelectorOption:
    """Opzione di selezione formato."""
    selector: str
    description: str
    requires_merge: bool
    priority: int


@dataclass
class DownloadPlan:
    """Piano di download risultante."""
    primary_selector: str
    primary_description: str
    fallback_selectors: List[str]
    merge_required: bool
    reason: str
    ffmpeg_required: bool


def get_fallback_chain(preset: str) -> List[str]:
    """
    Restituisce la chain di fallback per un preset.
    
    Args:
        preset: Nome del preset ('safe', 'mp4', 'custom')
        
    Returns:
        Lista ordinata di selector da provare
    """
    chains = {
        "safe": [
            "bestvideo+bestaudio/best",
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "best"
        ],
        "mp4": [
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "bestvideo+bestaudio/best",
            "best"
        ],
    }
    
    return chains.get(preset, ["bestvideo+bestaudio/best", "best"])


def analyze_probe_result(probe: FormatProbeResult) -> dict:
    """
    Analizza il risultato del probe per pianificare il download.
    
    Args:
        probe: Risultato probe formati
        
    Returns:
        Dict con analisi
    """
    return {
        "has_video_only": probe.has_video_only,
        "has_audio_only": probe.has_audio_only,
        "has_muxed": probe.has_muxed_format,
        "needs_merge": probe.has_video_only and probe.has_audio_only and not probe.has_muxed_format,
        "format_count": len(probe.formats),
        "muxed_count": sum(1 for f in probe.formats if f.is_muxed),
        "video_only_count": sum(1 for f in probe.formats if f.is_video),
        "audio_only_count": sum(1 for f in probe.formats if f.is_audio),
    }


def plan_download(
    probe: FormatProbeResult,
    preset: str,
    ffmpeg_info: BinaryInfo,
    custom_selector: Optional[str] = None
) -> DownloadPlan:
    """
    Pianifica il download basandosi sui formati disponibili.
    
    Args:
        probe: Risultato probe formati
        preset: Preset di formato ('safe', 'mp4', 'custom')
        ffmpeg_info: Informazioni su FFmpeg
        custom_selector: Selector personalizzato (solo per preset 'custom')
        
    Returns:
        DownloadPlan con strategia ottimale
    """
    logger.info(f"Pianificazione download con preset: {preset}")
    
    analysis = analyze_probe_result(probe)
    ffmpeg_available = ffmpeg_info.available
    
    # Selector base
    if preset == "custom" and custom_selector:
        primary_selector = custom_selector
        primary_desc = f"Custom: {custom_selector}"
        fallback_selectors = get_fallback_chain("safe")
    elif preset == "probe-only":
        return DownloadPlan(
            primary_selector="",
            primary_description="Modalità solo probe (nessun download)",
            fallback_selectors=[],
            merge_required=False,
            reason="Probeonly mode - no download",
            ffmpeg_required=False
        )
    else:
        fallback_chain = get_fallback_chain(preset)
        primary_selector = fallback_chain[0]
        primary_desc = f"Preset {preset}: {primary_selector}"
        fallback_selectors = fallback_chain[1:]
    
    # Determina se serve merge
    needs_merge = analysis["needs_merge"]
    merge_required = needs_merge and primary_selector != "best"
    
    # Determina se FFmpeg è richiesto
    ffmpeg_required = merge_required and not ffmpeg_available
    
    # Costruisci reason string
    reasons = []
    if analysis["has_video_only"]:
        reasons.append(f"{analysis['video_only_count']} formati video-only")
    if analysis["has_audio_only"]:
        reasons.append(f"{analysis['audio_only_count']} formati audio-only")
    if analysis["has_muxed"]:
        reasons.append(f"{analysis['muxed_count']} formati muxed")
    
    reason = f"Analisi: {', '.join(reasons)}. "
    
    if ffmpeg_required:
        reason += "FFmpeg richiesto per merge ma non disponibile. "
        reason += "Verrà usato fallback 'best' se disponibile."
    elif merge_required:
        reason += f"Merge richiesto (FFmpeg: {'disponibile' if ffmpeg_available else 'non disponibile'})."
    else:
        reason += "Nessun merge necessario."
    
    logger.info(reason)
    
    # Se FFmpeg non disponibile e merge richiesto, forza fallback a 'best'
    if ffmpeg_required and "best" not in fallback_selectors:
        fallback_selectors.append("best")
    
    return DownloadPlan(
        primary_selector=primary_selector,
        primary_description=primary_desc,
        fallback_selectors=fallback_selectors,
        merge_required=merge_required,
        reason=reason,
        ffmpeg_required=ffmpeg_required
    )


def get_selector_for_merge(preset: str) -> str:
    """
    Restituisce il selector appropriato per merge.
    
    Args:
        preset: Preset di formato
        
    Returns:
        Selector string
    """
    if preset == "mp4":
        return "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio"
    return "bestvideo+bestaudio/best"


def format_probe_summary(probe: FormatProbeResult) -> str:
    """
    Genera un riepilogo testuale del probe per logging/UI.
    
    Args:
        probe: Risultato probe formati
        
    Returns:
        Stringa riepilogo
    """
    lines = []
    
    if probe.title:
        lines.append(f"Titolo: {probe.title}")
    
    if probe.duration:
        lines.append(f"Durata: {probe.duration:.1f}s")
    
    lines.append(f"Formati totali: {len(probe.formats)}")
    
    video_count = sum(1 for f in probe.formats if f.is_video)
    audio_count = sum(1 for f in probe.formats if f.is_audio)
    muxed_count = sum(1 for f in probe.formats if f.is_muxed)
    
    lines.append(f"  - Video-only: {video_count}")
    lines.append(f"  - Audio-only: {audio_count}")
    lines.append(f"  - Muxed: {muxed_count}")
    
    if probe.has_video_only and probe.has_audio_only:
        lines.append("⚠️ Audio e video sono separati - merge richiesto")
    
    return "\n".join(lines)
