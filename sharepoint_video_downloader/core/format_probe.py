"""Probe formati disponibili con yt-dlp."""
import json
import subprocess
import logging
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

from config import config
from errors import AuthError, FormatError, ErrorCode

logger = logging.getLogger(__name__)


@dataclass
class FormatInfo:
    """Informazioni su un singolo formato."""
    format_id: str
    ext: str
    resolution: Optional[str]
    filesize: Optional[int]
    tbr: Optional[float]
    vcodec: Optional[str]
    acodec: Optional[str]
    format_note: Optional[str]
    height: Optional[int] = None
    width: Optional[int] = None
    abr: Optional[float] = None
    is_video: bool = False
    is_audio: bool = False
    is_muxed: bool = False


@dataclass
class FormatProbeResult:
    """Risultato probe formati."""
    success: bool
    url: str
    title: Optional[str] = None
    duration: Optional[float] = None
    formats: List[FormatInfo] = field(default_factory=list)
    has_video_only: bool = False
    has_audio_only: bool = False
    has_muxed_format: bool = False
    auth_failed: bool = False
    error_message: Optional[str] = None


def parse_ytdlp_list_formats(output: str) -> List[FormatInfo]:
    """
    Parse l'output di yt-dlp --list-formats.
    
    Args:
        output: Output JSON di yt-dlp --dump-json
        
    Returns:
        Lista di FormatInfo
    """
    formats: List[FormatInfo] = []
    
    for line in output.strip().split('\n'):
        line = line.strip()
        if not line:
            continue
        
        try:
            data = json.loads(line)
            
            format_id = str(data.get('format_id', ''))
            ext = data.get('ext', '')
            resolution = data.get('resolution')
            filesize = data.get('filesize')
            tbr = data.get('tbr')
            vcodec = data.get('vcodec')
            acodec = data.get('acodec')
            format_note = data.get('format_note')
            
            # Determina tipo di formato
            has_video = vcodec and vcodec != 'none'
            has_audio = acodec and acodec != 'none'
            is_video = has_video and not has_audio
            is_audio = has_audio and not has_video
            is_muxed = has_video and has_audio
            
            fmt = FormatInfo(
                format_id=format_id,
                ext=ext,
                resolution=resolution,
                filesize=filesize,
                tbr=tbr,
                vcodec=vcodec,
                acodec=acodec,
                format_note=format_note,
                is_video=is_video,
                is_audio=is_audio,
                is_muxed=is_muxed
            )
            formats.append(fmt)
            
        except json.JSONDecodeError:
            continue
    
    return formats


def probe_formats(
    url: str,
    cookie_file: str,
    ytdlp_path: str,
    timeout: int = config.PROBE_TIMEOUT
) -> FormatProbeResult:
    """
    Probe dei formati disponibili per un URL SharePoint.
    
    Args:
        url: URL SharePoint/Stream
        cookie_file: Percorso al file cookie
        ytdlp_path: Percorso a yt-dlp
        timeout: Timeout in secondi
        
    Returns:
        FormatProbeResult con i formati trovati
    """
    logger.info(f"Probe formati per: {url}")
    
    cmd = [
        ytdlp_path,
        "--dump-json",
        "--no-download",
        "--cookies", cookie_file,
        "--flat-playlist",
        url
    ]
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        
        if result.returncode != 0:
            stderr = result.stderr.lower()
            
            # Controlla errori di autenticazione
            auth_keywords = ['authentication', 'auth', 'unauthorized', '401', '403', 'login', 'permission']
            if any(keyword in stderr for keyword in auth_keywords):
                return FormatProbeResult(
                    success=False,
                    url=url,
                    auth_failed=True,
                    error_message="Autenticazione fallita. Cookie scaduti o non validi."
                )
            
            # Altro errore
            return FormatProbeResult(
                success=False,
                url=url,
                error_message=f"Probe fallito: {result.stderr[:500]}"
            )
        
        # Parse output JSON
        lines = result.stdout.strip().split('\n')
        formats: List[FormatInfo] = []
        title = None
        duration = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            try:
                data = json.loads(line)
                title = title or data.get('title')
                duration = duration or data.get('duration')
                
                # Estrai formati
                video_fmts = data.get('formats', [])
                for fmt_data in video_fmts:
                    format_id = str(fmt_data.get('format_id', ''))
                    ext = fmt_data.get('ext', '')
                    resolution = fmt_data.get('resolution')
                    filesize = fmt_data.get('filesize')
                    tbr = fmt_data.get('tbr')
                    vcodec = fmt_data.get('vcodec')
                    acodec = fmt_data.get('acodec')
                    format_note = fmt_data.get('format_note')
                    
                    # Estrai height e abr
                    height = fmt_data.get('height')
                    width = fmt_data.get('width')
                    abr = fmt_data.get('abr')
                    
                    has_video = vcodec and vcodec != 'none'
                    has_audio = acodec and acodec != 'none'
                    
                    fmt = FormatInfo(
                        format_id=format_id,
                        ext=ext,
                        resolution=resolution,
                        filesize=filesize,
                        tbr=tbr,
                        vcodec=vcodec,
                        acodec=acodec,
                        format_note=format_note,
                        height=height,
                        width=width,
                        abr=abr,
                        is_video=has_video and not has_audio,
                        is_audio=has_audio and not has_video,
                        is_muxed=has_video and has_audio
                    )
                    formats.append(fmt)
                    
            except json.JSONDecodeError:
                continue
        
        # Analizza formati
        has_video_only = any(f.is_video for f in formats)
        has_audio_only = any(f.is_audio for f in formats)
        has_muxed_format = any(f.is_muxed for f in formats)
        
        logger.info(
            f"Formati trovati: {len(formats)} "
            f"(video-only: {has_video_only}, "
            f"audio-only: {has_audio_only}, "
            f"muxed: {has_muxed_format})"
        )
        
        return FormatProbeResult(
            success=True,
            url=url,
            title=title,
            duration=duration,
            formats=formats,
            has_video_only=has_video_only,
            has_audio_only=has_audio_only,
            has_muxed_format=has_muxed_format
        )
        
    except subprocess.TimeoutExpired:
        return FormatProbeResult(
            success=False,
            url=url,
            error_message=f"Probe timeout dopo {timeout} secondi"
        )
    except Exception as e:
        return FormatProbeResult(
            success=False,
            url=url,
            error_message=f"Errore probe: {str(e)}"
        )


def probe_formats_safe(
    url: str,
    cookie_file: str,
    ytdlp_path: str
) -> FormatProbeResult:
    """
    Wrapper sicuro per probe_formats con gestione errori.
    
    Args:
        url: URL SharePoint/Stream
        cookie_file: Percorso al file cookie
        ytdlp_path: Percorso a yt-dlp
        
    Returns:
        FormatProbeResult (mai solleva eccezioni)
    """
    try:
        return probe_formats(url, cookie_file, ytdlp_path)
    except AuthError:
        return FormatProbeResult(
            success=False,
            url=url,
            auth_failed=True,
            error_message="Autenticazione fallita"
        )
    except Exception as e:
        return FormatProbeResult(
            success=False,
            url=url,
            error_message=str(e)
        )
