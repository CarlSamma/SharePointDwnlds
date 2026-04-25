"""Interfaccia CLI per SharePoint Video Downloader."""
import sys
import logging
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, Callable
import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel
from rich.table import Table
from rich import print as rprint

# Import progetto
from config import config, ensure_directories
from errors import ErrorCode, get_error_message, AppError
from validators import validate_sharepoint_url, validate_cookie_file
from core import (
    resolve_binaries,
    probe_formats,
    plan_download,
    execute_download,
    execute_download_with_fallback,
    validate_media_complete,
    format_probe_summary,
    BinaryResolverResult,
)
from core.binary_resolver import validate_ffmpeg_for_merge

# CLI App
app = typer.Typer(
    name="sharepoint-video-downloader",
    help="Download video da SharePoint/Microsoft Stream con garanzia audio",
    add_completion=False,
)

console = Console()


def setup_logging(log_file: Optional[str] = None, verbose: bool = False) -> None:
    """Configura il logging."""
    ensure_directories()
    
    level = logging.DEBUG if verbose else logging.INFO
    
    handlers = [logging.StreamHandler()]
    
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_path))
    
    logging.basicConfig(
        level=level,
        format=config.LOG_FORMAT,
        handlers=handlers
    )


def log_audit(
    data: dict,
    log_file: Optional[str] = None
) -> None:
    """Scrive log strutturato JSON per audit."""
    if not config.JSON_LOG:
        return
    
    ensure_directories()
    
    log_path = Path(log_file) if log_file else config.LOG_DIR / f"audit_{datetime.now():%Y%m%d}.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(data, ensure_ascii=False) + '\n')


@app.command()
def download(
    sharepoint_url: str = typer.Option(
        ...,
        "--sharepoint-url",
        "-u",
        help="URL SharePoint/Stream completo",
    ),
    cookies: str = typer.Option(
        ...,
        "--cookies",
        "-c",
        help="Percorso al file cookie Netscape",
    ),
    output: str = typer.Option(
        ...,
        "--output",
        "-o",
        help="Percorso output (file o directory)",
    ),
    format_preset: str = typer.Option(
        "safe",
        "--format-preset",
        "-f",
        help="Preset formato: safe, mp4, custom, probe-only",
    ),
    format_selector: Optional[str] = typer.Option(
        None,
        "--format-selector",
        help="Selector personalizzato (solo per preset=custom)",
    ),
    ytdlp_path: Optional[str] = typer.Option(
        None,
        "--yt-dlp-path",
        help="Path a yt-dlp (default: cerca nel PATH)",
    ),
    ffmpeg_path: Optional[str] = typer.Option(
        None,
        "--ffmpeg-path",
        help="Path a ffmpeg (default: cerca nel PATH)",
    ),
    verify_audio: bool = typer.Option(
        True,
        "--verify-audio/--no-verify-audio",
        help="Verifica audio nel file finale",
    ),
    write_log: bool = typer.Option(
        True,
        "--write-log/--no-write-log",
        help="Scrivi log di audit",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Output verbose",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Solo probe, nessun download",
    ),
) -> None:
    """Scarica un video da SharePoint/Stream."""
    
    # Setup logging
    log_file = str(config.LOG_DIR / f"download_{datetime.now():%Y%m%d_%H%M%S}.log") if write_log else None
    setup_logging(log_file, verbose)
    
    logger = logging.getLogger(__name__)
    correlation_id = datetime.now().strftime("%Y%m%d%H%M%S")
    
    audit_data = {
        "timestamp": datetime.now().isoformat(),
        "correlation_id": correlation_id,
        "url": sharepoint_url,
        "cookie_hash": None,  # Non loggare cookie
        "format_preset": format_preset,
        "output": output,
    }
    
    try:
        # === VALIDAZIONE URL ===
        console.print("\n[cyan]1. Validazione URL...[/cyan]")
        url_result = validate_sharepoint_url(sharepoint_url)
        if not url_result.is_valid:
            console.print(f"[red]✗ URL non valido: {url_result.error}[/red]")
            raise typer.Exit(1)
        console.print(f"[green]✓ URL valido[/green] (ID: {url_result.video_id})")
        
        # === VALIDAZIONE COOKIE ===
        console.print("\n[cyan]2. Validazione cookie...[/cyan]")
        cookie_result = validate_cookie_file(cookies)
        audit_data["cookie_hash"] = cookie_result.file_hash
        if not cookie_result.is_valid:
            console.print(f"[red]✗ Cookie non valido: {cookie_result.error}[/red]")
            raise typer.Exit(1)
        console.print(f"[green]✓ Cookie valido[/green] (trovati: {', '.join(cookie_result.found_cookies or [])})")
        
        # === RISOLUZIONE BINARI ===
        console.print("\n[cyan]3. Rilevamento binari...[/cyan]")
        try:
            binaries = resolve_binaries(ytdlp_path, ffmpeg_path)
            audit_data["ytdlp_path"] = binaries.ytdlp.path
            audit_data["ffmpeg_path"] = binaries.ffmpeg.path if binaries.ffmpeg.available else None
            
            console.print(f"[green]✓ yt-dlp[/green]: {binaries.ytdlp.path}")
            if binaries.ffmpeg.available:
                console.print(f"[green]✓ ffmpeg[/green]: {binaries.ffmpeg.path}")
            else:
                console.print(f"[yellow]⚠ ffmpeg non trovato[/yellow] - merge non disponibile")
        except AppError as e:
            console.print(f"[red]✗ {e}[/red]")
            raise typer.Exit(1)
        
        # === PROBE FORMATI ===
        console.print("\n[cyan]4. Probe formati...[/cyan]")
        probe_result = probe_formats(
            url=sharepoint_url,
            cookie_file=cookies,
            ytdlp_path=binaries.ytdlp.path
        )
        
        if probe_result.auth_failed:
            console.print("[red]✗ Autenticazione fallita[/red]")
            console.print(f"   {probe_result.error_message}")
            audit_data["result"] = "FAILED_AUTH"
            log_audit(audit_data, log_file)
            raise typer.Exit(1)
        
        if not probe_result.success:
            console.print(f"[red]✗ Probe fallito: {probe_result.error_message}[/red]")
            audit_data["result"] = "FAILED_PROBE"
            log_audit(audit_data, log_file)
            raise typer.Exit(1)
        
        console.print(Panel(format_probe_summary(probe_result), title="Formati trovati"))
        
        # Dry-run mode
        if dry_run:
            console.print("\n[yellow]Modalità dry-run: download non eseguito[/yellow]")
            raise typer.Exit(0)
        
        # === PIANIFICAZIONE DOWNLOAD ===
        console.print("\n[cyan]5. Pianificazione download...[/cyan]")
        download_plan = plan_download(
            probe=probe_result,
            preset=format_preset,
            ffmpeg_info=binaries.ffmpeg,
            custom_selector=format_selector
        )
        
        console.print(f"[blue]{download_plan.reason}[/blue]")
        console.print(f"   Selector: {download_plan.primary_selector}")
        
        audit_data["selector_planned"] = download_plan.primary_selector
        audit_data["merge_required"] = download_plan.merge_required
        
        # Check FFmpeg se merge richiesto
        if download_plan.ffmpeg_required:
            console.print("[red]✗ FFmpeg richiesto ma non disponibile[/red]")
            audit_data["result"] = "FAILED_FFMPEG_NOT_FOUND"
            log_audit(audit_data, log_file)
            raise typer.Exit(1)
        
        # === DOWNLOAD ===
        console.print("\n[cyan]6. Download in corso...[/cyan]")
        
        all_selectors = [download_plan.primary_selector] + download_plan.fallback_selectors
        
        download_result = execute_download_with_fallback(
            url=sharepoint_url,
            cookie_file=cookies,
            ytdlp_path=binaries.ytdlp.path,
            output_path=output,
            selectors=all_selectors,
            ffmpeg_path=binaries.ffmpeg.path if binaries.ffmpeg.available else None
        )
        
        audit_data["selector_used"] = download_result.selector_used
        audit_data["merge_performed"] = download_result.merge_performed
        
        if not download_result.success:
            console.print(f"[red]✗ Download fallito: {download_result.error_message}[/red]")
            audit_data["result"] = "FAILED_DOWNLOAD"
            log_audit(audit_data, log_file)
            raise typer.Exit(1)
        
        console.print(f"[green]✓ Download completato[/green]")
        console.print(f"   File: {download_result.output_path}")
        
        # === VALIDAZIONE AUDIO ===
        if verify_audio and binaries.ffprobe.available and download_result.output_path:
            console.print("\n[cyan]7. Verifica audio...[/cyan]")
            validation = validate_media_complete(
                file_path=download_result.output_path,
                ffprobe_path=binaries.ffprobe.path,
                expected_duration=probe_result.duration
            )
            
            audit_data["audio_validation"] = {
                "has_audio": validation.audio_validation.has_audio if validation.audio_validation else False,
                "codec": validation.audio_validation.codec if validation.audio_validation else None,
                "tracks": validation.audio_validation.audio_tracks if validation.audio_validation else 0,
            }
            
            if not validation.audio_validation or not validation.audio_validation.has_audio:
                console.print("[red]✗ File senza traccia audio![/red]")
                audit_data["result"] = "FAILED_AUDIO_VALIDATION"
                log_audit(audit_data, log_file)
                raise typer.Exit(1)
            
            console.print(
                f"[green]✓ Audio presente[/green]: "
                f"{validation.audio_validation.codec}, "
                f"{validation.audio_validation.audio_tracks} tracce"
            )
        
        # === SUCCESS ===
        audit_data["result"] = "SUCCESS" if download_result.selector_used == download_plan.primary_selector else "SUCCESS_WITH_FALLBACK"
        audit_data["output_file"] = download_result.output_path
        log_audit(audit_data, log_file)
        
        result_msg = "[green]✓ SUCCESS[/green]" if audit_data["result"] == "SUCCESS" else "[yellow]✓ SUCCESS WITH FALLBACK[/yellow]"
        console.print(f"\n{result_msg}")
        console.print(f"   File: {download_result.output_path}")
        
    except AppError as e:
        console.print(f"\n[red]Errore: {e}[/red]")
        audit_data["result"] = e.code.value if hasattr(e, 'code') else "FAILED"
        audit_data["error"] = str(e)
        log_audit(audit_data, log_file)
        raise typer.Exit(1)
    except KeyboardInterrupt:
        console.print("\n[yellow]Operazione annullata dall'utente[/yellow]")
        audit_data["result"] = "CANCELLED"
        log_audit(audit_data, log_file)
        raise typer.Exit(130)
    except Exception as e:
        console.print(f"\n[red]Errore inatteso: {e}[/red]")
        audit_data["result"] = "FAILED"
        audit_data["error"] = str(e)
        log_audit(audit_data, log_file)
        raise typer.Exit(1)


@app.command()
def probe(
    sharepoint_url: str = typer.Option(
        ...,
        "--sharepoint-url",
        "-u",
        help="URL SharePoint/Stream",
    ),
    cookies: str = typer.Option(
        ...,
        "--cookies",
        "-c",
        help="Percorso al file cookie",
    ),
    ytdlp_path: Optional[str] = typer.Option(
        None,
        "--yt-dlp-path",
    ),
    verbose: bool = typer.Option(False, "-v"),
) -> None:
    """Mostra i formati disponibili senza scaricare."""
    setup_logging(None, verbose)
    
    # Validazione
    url_result = validate_sharepoint_url(sharepoint_url)
    if not url_result.is_valid:
        console.print(f"[red]✗ URL non valido: {url_result.error}[/red]")
        raise typer.Exit(1)
    
    cookie_result = validate_cookie_file(cookies)
    if not cookie_result.is_valid:
        console.print(f"[red]✗ Cookie non valido: {cookie_result.error}[/red]")
        raise typer.Exit(1)
    
    # Risolvi yt-dlp
    try:
        binaries = resolve_binaries(ytdlp_path, None)
    except AppError as e:
        console.print(f"[red]✗ {e}[/red]")
        raise typer.Exit(1)
    
    # Probe
    console.print("\n[cyan]Probe formati...[/cyan]")
    probe_result = probe_formats(
        url=sharepoint_url,
        cookie_file=cookies,
        ytdlp_path=binaries.ytdlp.path
    )
    
    if not probe_result.success:
        console.print(f"[red]✗ Probe fallito: {probe_result.error_message}[/red]")
        raise typer.Exit(1)
    
    console.print(Panel(format_probe_summary(probe_result), title="Formati disponibili"))


@app.command()
def check(
    ytdlp_path: Optional[str] = typer.Option(None, "--yt-dlp-path"),
    ffmpeg_path: Optional[str] = typer.Option(None, "--ffmpeg-path"),
) -> None:
    """Verifica la disponibilità dei binari."""
    
    console.print("\n[cyan]Verifica binari...[/cyan]\n")
    
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Binario")
    table.add_column("Stato")
    table.add_column("Path")
    table.add_column("Versione")
    
    try:
        binaries = resolve_binories(ytdlp_path, ffmpeg_path)
        
        table.add_row(
            "yt-dlp",
            "[green]✓ Disponibile[/green]",
            binaries.ytdlp.path or "-",
            binaries.ytdlp.version or "-"
        )
        
        table.add_row(
            "ffmpeg",
            "[green]✓ Disponibile[/green]" if binaries.ffmpeg.available else "[red]✗ Non trovato[/red]",
            binaries.ffmpeg.path or "-",
            binaries.ffmpeg.version or "-"
        )
        
        table.add_row(
            "ffprobe",
            "[green]✓ Disponibile[/green]" if binaries.ffprobe.available else "[red]✗ Non trovato[/red]",
            binaries.ffprobe.path or "-",
            binaries.ffprobe.version or "-"
        )
        
        console.print(table)
        
    except AppError as e:
        console.print(f"[red]✗ {e}[/red]")
        raise typer.Exit(1)


def main():
    """Entry point principale."""
    app()


if __name__ == "__main__":
    main()
