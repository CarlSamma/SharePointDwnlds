"""Codici errore custom per l'applicazione."""
from enum import Enum
from dataclasses import dataclass
from typing import Optional


class ErrorCode(Enum):
    """Codici errore dell'applicazione."""
    
    SUCCESS = "SUCCESS"
    SUCCESS_WITH_FALLBACK = "SUCCESS_WITH_FALLBACK"
    FAILED_AUTH = "FAILED_AUTH"
    FAILED_YTDLP_NOT_FOUND = "FAILED_YTDLP_NOT_FOUND"
    FAILED_FFMPEG_NOT_FOUND = "FAILED_FFMPEG_NOT_FOUND"
    FAILED_FORMAT = "FAILED_FORMAT"
    FAILED_MERGE = "FAILED_MERGE"
    FAILED_AUDIO_VALIDATION = "FAILED_AUDIO_VALIDATION"
    FAILED_NETWORK = "FAILED_NETWORK"
    FAILED_URL_INVALID = "FAILED_URL_INVALID"
    FAILED_COOKIE_INVALID = "FAILED_COOKIE_INVALID"
    FAILED_COOKIE_MISSING = "FAILED_COOKIE_MISSING"
    FAILED_OUTPUT_PATH = "FAILED_OUTPUT_PATH"
    FAILED_PROBE = "FAILED_PROBE"
    FAILED_DOWNLOAD = "FAILED_DOWNLOAD"
    FAILED_FILE_NOT_FOUND = "FAILED_FILE_NOT_FOUND"


@dataclass
class AppError(Exception):
    """Eccezione base dell'applicazione."""
    
    code: ErrorCode
    message: str
    details: Optional[str] = None
    
    def __str__(self) -> str:
        base = f"[{self.code.value}] {self.message}"
        if self.details:
            base += f" | Details: {self.details}"
        return base


@dataclass
class AuthError(AppError):
    """Errore di autenticazione."""
    pass


@dataclass
class BinaryNotFoundError(AppError):
    """Binario non trovato."""
    pass


@dataclass
class FormatError(AppError):
    """Errore formato."""
    pass


@dataclass
class MergeError(AppError):
    """Errore merge audio/video."""
    pass


@dataclass
class AudioValidationError(AppError):
    """File senza traccia audio."""
    pass


@dataclass
class NetworkError(AppError):
    """Errore di rete."""
    pass


@dataclass
class ValidationError(AppError):
    """Errore validazione input."""
    pass


# Mappatura codici -> messaggi utente
ERROR_MESSAGES = {
    ErrorCode.SUCCESS: "Download completato con successo.",
    ErrorCode.SUCCESS_WITH_FALLBACK: "Download completato con strategia fallback.",
    ErrorCode.FAILED_AUTH: "Sessione Microsoft 365 non valida o permessi insufficienti sul video.",
    ErrorCode.FAILED_YTDLP_NOT_FOUND: "Impossibile trovare yt-dlp. Configurare il path del binario.",
    ErrorCode.FAILED_FFMPEG_NOT_FOUND: "FFmpeg non disponibile: impossibile fondere audio e video separati.",
    ErrorCode.FAILED_FORMAT: "Nessun formato compatibile trovato per il preset selezionato.",
    ErrorCode.FAILED_MERGE: "Download effettuato ma unione audio/video non riuscita.",
    ErrorCode.FAILED_AUDIO_VALIDATION: "Il file scaricato non contiene una traccia audio valida.",
    ErrorCode.FAILED_NETWORK: "Download interrotto per problema di rete o accesso remoto.",
    ErrorCode.FAILED_URL_INVALID: "URL SharePoint/Stream non valido.",
    ErrorCode.FAILED_COOKIE_INVALID: "File cookie non valido o in formato non riconosciuto.",
    ErrorCode.FAILED_COOKIE_MISSING: "Cookie di autenticazione Microsoft 365 mancanti nel file.",
    ErrorCode.FAILED_OUTPUT_PATH: "Percorso di output non valido o non scrivibile.",
    ErrorCode.FAILED_PROBE: "Impossibile enumerare i formati disponibili.",
    ErrorCode.FAILED_DOWNLOAD: "Download fallito.",
    ErrorCode.FAILED_FILE_NOT_FOUND: "File di output non trovato dopo il download.",
}


def get_error_message(code: ErrorCode) -> str:
    """Restituisce il messaggio utente per il codice errore."""
    return ERROR_MESSAGES.get(code, "Errore sconosciuto.")
