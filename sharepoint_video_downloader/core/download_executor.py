"""Esecuzione download con yt-dlp."""
import os
import subprocess
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

from config import config
from errors import NetworkError, ErrorCode, AppError

logger = logging.getLogger(__name__)


@dataclass
class DownloadResult:
    """Risultato download."""
    success: bool
    output_path: Optional[str]
    selector_used: str
    merge_performed: bool
    stdout: str
    stderr: str
    exit_code: int
    error_message: Optional[str] = None


def sanitize_filename(filename: str) -> str:
    """
    Sanifica un nome file per renderlo sicuro.
    
    Args:
        filename: Nome file da sanificare
        
    Returns:
        Nome file sanificato
    """
    # Caratteri non ammessi nei nomi file
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, '_')
    
    # Limita lunghezza
    if len(filename) > 200:
        filename = filename[:200]
    
    return filename


def build_output_template(output_path: str) -> str:
    """
    Costruisce il template di output per yt-dlp.
    
    Args:
        output_path: Percorso output desiderato
        
    Returns:
        Template string per yt-dlp
    """
    path = Path(output_path)
    
    # Se è un file specifico, usa quello come template
    if path.suffix:
        return str(path)
    
    # Altrimenti è una directory, aggiungi template
    return str(path / "%(title)s.%(ext)s")


def execute_download(
    url: str,
    cookie_file: str,
    ytdlp_path: str,
    output_path: str,
    selector: str,
    ffmpeg_path: Optional[str] = None,
    merge_output_format: str = "mp4",
    timeout: int = config.DOWNLOAD_TIMEOUT
) -> DownloadResult:
    """
    Esegue il download di un video.
    
    Args:
        url: URL SharePoint/Stream
        cookie_file: Percorso al file cookie
        ytdlp_path: Percorso a yt-dlp
        output_path: Percorso output finale
        selector: Format selector yt-dlp
        ffmpeg_path: Path opzionale a FFmpeg
        merge_output_format: Formato output per merge
        timeout: Timeout in secondi
        
    Returns:
        DownloadResult con esito download
    """
    logger.info(f"Download started: {url}")
    logger.info(f"Selector: {selector}")
    logger.info(f"Output: {output_path}")
    
    # Costruisci comando
    cmd = [
        ytdlp_path,
        "--cookies", cookie_file,
        "-f", selector,
        "--merge-output-format", merge_output_format,
    ]
    
    # Aggiungi ffmpeg-location se specificato
    if ffmpeg_path:
        cmd.extend(["--ffmpeg-location", ffmpeg_path])
    
    # Output template
    output_template = build_output_template(output_path)
    cmd.extend(["-o", output_template])
    
    # Aggiungi URL
    cmd.append(url)
    
    logger.debug(f"Comando: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        
        stdout = result.stdout
        stderr = result.stderr
        
        logger.debug(f"yt-dlp exit code: {result.returncode}")
        if stderr:
            logger.debug(f"yt-dlp stderr: {stderr[:500]}")
        
        # Determina output path effettivo
        actual_output = None
        if result.returncode == 0:
            # yt-dlp输出输出文件名在stdout中
            for line in stdout.split('\n'):
                if '[download] Destination:' in line or '[download] Merging' in line:
                    actual_output = line.split('Destination:')[-1].strip()
                    break
            
            # Se non trovato, usa il path previsto
            if not actual_output:
                path = Path(output_path)
                if path.is_file():
                    actual_output = str(path.absolute())
                elif path.is_dir():
                    # Cerca il file scaricato nella directory
                    for f in path.glob("*"):
                        if f.is_file() and f.stat().st_size > config.MIN_FILE_SIZE:
                            actual_output = str(f.absolute())
                            break
        
        # Verifica merge
        merge_performed = '[download] Merging' in stdout or 'merging' in stderr.lower()
        
        # Check for errors
        if result.returncode != 0:
            stderr_lower = stderr.lower()
            
            # Errori di rete
            if any(x in stderr_lower for x in ['connection', 'timeout', 'network', 'errno']):
                return DownloadResult(
                    success=False,
                    output_path=None,
                    selector_used=selector,
                    merge_performed=False,
                    stdout=stdout,
                    stderr=stderr,
                    exit_code=result.returncode,
                    error_message="Errore di rete durante il download"
                )
            
            # Errore generico
            return DownloadResult(
                success=False,
                output_path=actual_output,
                selector_used=selector,
                merge_performed=merge_performed,
                stdout=stdout,
                stderr=stderr,
                exit_code=result.returncode,
                error_message=f"Download fallito (codice {result.returncode})"
            )
        
        return DownloadResult(
            success=True,
            output_path=actual_output,
            selector_used=selector,
            merge_performed=merge_performed,
            stdout=stdout,
            stderr=stderr,
            exit_code=result.returncode
        )
        
    except subprocess.TimeoutExpired:
        return DownloadResult(
            success=False,
            output_path=None,
            selector_used=selector,
            merge_performed=False,
            stdout="",
            stderr="",
            exit_code=-1,
            error_message=f"Download timeout dopo {timeout} secondi"
        )
    except Exception as e:
        return DownloadResult(
            success=False,
            output_path=None,
            selector_used=selector,
            merge_performed=False,
            stdout="",
            stderr=str(e),
            exit_code=-1,
            error_message=f"Errore download: {str(e)}"
        )


def execute_download_with_fallback(
    url: str,
    cookie_file: str,
    ytdlp_path: str,
    output_path: str,
    selectors: list,
    ffmpeg_path: Optional[str] = None
) -> DownloadResult:
    """
    Esegue download con fallback automatico tra selector.
    
    Args:
        url: URL SharePoint/Stream
        cookie_file: Percorso al file cookie
        ytdlp_path: Percorso a yt-dlp
        output_path: Percorso output finale
        selectors: Lista di selector da provare in ordine
        ffmpeg_path: Path opzionale a FFmpeg
        
    Returns:
        DownloadResult del primo tentativo riuscito
    """
    for i, selector in enumerate(selectors):
        logger.info(f"Tentativo {i+1}/{len(selectors)} con selector: {selector}")
        
        result = execute_download(
            url=url,
            cookie_file=cookie_file,
            ytdlp_path=ytdlp_path,
            output_path=output_path,
            selector=selector,
            ffmpeg_path=ffmpeg_path
        )
        
        if result.success:
            if i > 0:
                logger.info(f"Download riuscito con fallback (tentativo {i+1})")
            return result
        else:
            logger.warning(f"Tentativo {i+1} fallito: {result.error_message}")
    
    # Tutti i tentativi falliti
    last_result = result
    return DownloadResult(
        success=False,
        output_path=None,
        selector_used=selectors[-1] if selectors else "",
        merge_performed=False,
        stdout=last_result.stdout,
        stderr=last_result.stderr,
        exit_code=last_result.exit_code,
        error_message="Tutti i tentativi di download falliti"
    )
