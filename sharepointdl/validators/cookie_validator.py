"""Validazione file cookie in formato Netscape."""
import re
import hashlib
from pathlib import Path
from typing import Tuple, Optional, List
from dataclasses import dataclass

from config import config
from errors import ValidationError, ErrorCode, AuthError


@dataclass
class CookieValidationResult:
    """Risultato validazione cookie."""
    is_valid: bool
    file_path: str
    file_hash: Optional[str] = None
    found_cookies: List[str] = None
    required_cookies_found: bool = False
    error: Optional[str] = None


def compute_file_hash(file_path: Path) -> str:
    """
    Calcola hash SHA256 del file (senza esporre contenuto).
    
    Args:
        file_path: Percorso al file
        
    Returns:
        Hash SHA256 esadecimale
    """
    sha256 = hashlib.sha256()
    with open(file_path, 'rb') as f:
        sha256.update(f.read())
    return sha256.hexdigest()


def validate_cookie_file(file_path: str, debug: bool = False) -> CookieValidationResult:
    """
    Valida un file cookie in formato Netscape.
    
    Il file deve:
    - Esistere
    - Essere leggibile
    - Contenere righe in formato Netscape cookie format
    - Contenere almeno uno tra rtFa e FedAuth
    
    Args:
        file_path: Percorso al file cookie
        debug: Se True, aggiunge info dettagliate di debug
        
    Returns:
        CookieValidationResult con esito validazione
    """
    if not file_path:
        return CookieValidationResult(
            is_valid=False,
            file_path="",
            error="Percorso file cookie non specificato"
        )
    
    path = Path(file_path)
    
    # Verifica esistenza
    if not path.exists():
        return CookieValidationResult(
            is_valid=False,
            file_path=file_path,
            error=f"File cookie non trovato: {file_path}"
        )
    
    # Verifica sia un file
    if not path.is_file():
        return CookieValidationResult(
            is_valid=False,
            file_path=file_path,
            error=f"Il percorso non è un file: {file_path}"
        )
    
    # Calcola hash per logging (non espone contenuto)
    try:
        file_hash = compute_file_hash(path)
    except Exception as e:
        return CookieValidationResult(
            is_valid=False,
            file_path=file_path,
            error=f"Impossibile leggere il file cookie: {str(e)}"
        )
    
    # Leggi e valida contenuto
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        return CookieValidationResult(
            is_valid=False,
            file_path=file_path,
            error=f"Errore lettura file: {str(e)}"
        )
    
    # Parse formato Netscape
    lines = content.strip().split('\n')
    cookie_names: List[str] = []
    valid_format = False
    
    for line in lines:
        line = line.strip()
        # Ignora commenti e righe vuote
        if not line or line.startswith('#'):
            continue
        
        # Netscape cookie format: domain\tinclude_subdomains\tpath\tsecure\texpiration\tname\tvalue
        parts = line.split('\t')
        if len(parts) >= 6:
            valid_format = True
            cookie_name = parts[5].strip()  # parts[5] è il nome del cookie
            if cookie_name:
                cookie_names.append(cookie_name)
    
    if not valid_format:
        return CookieValidationResult(
            is_valid=False,
            file_path=file_path,
            file_hash=file_hash,
            error="Formato file cookie non riconosciuto (non sembra formato Netscape)"
        )
    
    # Verifica cookie Microsoft 365 richiesti
    required_found = [
        req for req in config.REQUIRED_COOKIES 
        if req in cookie_names
    ]
    
    required_cookies_found = len(required_found) > 0
    missing_cookies = [
        req for req in config.REQUIRED_COOKIES 
        if req not in cookie_names
    ]
    
    if not required_cookies_found:
        return CookieValidationResult(
            is_valid=False,
            file_path=file_path,
            file_hash=file_hash,
            found_cookies=cookie_names,
            required_cookies_found=False,
            error=f"Cookie Microsoft 365 mancanti: {', '.join(missing_cookies)}"
        )
    
    return CookieValidationResult(
        is_valid=True,
        file_path=file_path,
        file_hash=file_hash,
        found_cookies=cookie_names,
        required_cookies_found=required_cookies_found
    )


def validate_cookie_file_or_raise(file_path: str) -> CookieValidationResult:
    """
    Valida file cookie e solleva eccezione se non valido.
    
    Args:
        file_path: Percorso al file cookie
        
    Returns:
        CookieValidationResult se valido
        
    Raises:
        ValidationError: se il file non è valido
        AuthError: se i cookie di autenticazione mancano
    """
    result = validate_cookie_file(file_path)
    
    if not result.is_valid:
        if "mancanti" in (result.error or "").lower():
            raise AuthError(
                code=ErrorCode.FAILED_COOKIE_MISSING,
                message="Cookie di autenticazione Microsoft 365 mancanti nel file",
                details=result.error
            )
        raise ValidationError(
            code=ErrorCode.FAILED_COOKIE_INVALID,
            message="File cookie non valido",
            details=result.error
        )
    
    return result
