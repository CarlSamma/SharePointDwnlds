"""Configurazione globale del progetto."""
import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AppConfig:
    """Configurazione applicazione."""
    
    # Directory applicazione
    APP_DIR: Path = field(default_factory=lambda: Path(__file__).parent)
    
    # Directory log
    LOG_DIR: Path = field(default_factory=lambda: Path.home() / ".sharepoint_video_downloader" / "logs")
    
    # Directory downloads
    DOWNLOADS_DIR: Path = field(default_factory=lambda: Path.home() / ".sharepoint_video_downloader" / "downloads")
    
    # Formato preset predefiniti
    FORMAT_PRESETS: dict = field(default_factory=lambda: {
        "safe": "bestvideo+bestaudio/best",
        "mp4": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "probe-only": None,  # Solo probe, nessun download
    })
    
    # Timeout operazioni (secondi)
    PROBE_TIMEOUT: int = 30
    DOWNLOAD_TIMEOUT: int = 3600  # 1 ora
    
    # Numero max retry fallback
    MAX_FALLBACK_RETRIES: int = 2
    
    # Dimensione minima file output (bytes) - per validazione
    MIN_FILE_SIZE: int = 1024  # 1KB
    
    # Formato log
    LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    JSON_LOG: bool = True
    
    # Pattern URL SharePoint
    SHAREPOINT_URL_PATTERNS: list = field(default_factory=lambda: [
        "sharepoint.com",
        "microsoftstream.com",
    ])
    
    # Cookie richiesti per autenticazione Microsoft 365
    REQUIRED_COOKIES: list = field(default_factory=lambda: ["rtFa", "FedAuth"])
    
    # Dimensione chunk per download (bytes)
    DOWNLOAD_CHUNK_SIZE: int = 8192


# Istanza globale configurazione
config = AppConfig()


def ensure_directories() -> None:
    """Crea le directory necessarie se non esistono."""
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    config.DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
