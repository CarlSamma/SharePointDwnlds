"""Validazione URL SharePoint/Stream."""
import re
from urllib.parse import urlparse, parse_qs
from typing import Tuple, Optional
from dataclasses import dataclass

from config import config
from errors import ValidationError, ErrorCode


@dataclass
class URLValidationResult:
    """Risultato validazione URL."""
    is_valid: bool
    url: str
    video_id: Optional[str] = None
    referrer: Optional[str] = None
    referrer_scenario: Optional[str] = None
    error: Optional[str] = None


def validate_sharepoint_url(url: str) -> URLValidationResult:
    """
    Valida un URL SharePoint/Stream.
    
    L'URL deve essere accettato se:
    - schema https
    - host contiene sharepoint.com o microsoftstream.com
    - path contiene /_layouts/15/stream.aspx
    - query contiene id= valorizzato
    
    Args:
        url: URL da validare
        
    Returns:
        URLValidationResult con esito validazione
    """
    if not url or not isinstance(url, str):
        return URLValidationResult(
            is_valid=False,
            url=url or "",
            error="URL vuoto o non valido"
        )
    
    # Pulisci URL da spazi bianchi
    url = url.strip()
    
    try:
        parsed = urlparse(url)
    except Exception as e:
        return URLValidationResult(
            is_valid=False,
            url=url,
            error=f"URL non valido: {str(e)}"
        )
    
    # Verifica schema HTTPS
    if parsed.scheme.lower() != "https":
        return URLValidationResult(
            is_valid=False,
            url=url,
            error="L'URL deve usare il protocollo HTTPS"
        )
    
    # Verifica host SharePoint/Stream
    host_valid = any(
        pattern in parsed.netloc.lower() 
        for pattern in config.SHAREPOINT_URL_PATTERNS
    )
    
    if not host_valid:
        return URLValidationResult(
            is_valid=False,
            url=url,
            error=f"Host non riconosciuto come SharePoint/Stream: {parsed.netloc}"
        )
    
    # Verifica path stream.aspx
    if "/_layouts/15/stream.aspx" not in parsed.path.lower():
        return URLValidationResult(
            is_valid=False,
            url=url,
            error="URL non sembra essere un endpoint di streaming SharePoint"
        )
    
    # Parse query parameters
    query_params = parse_qs(parsed.query)
    
    # Verifica presenza ID
    video_id_list = query_params.get("id", [])
    if not video_id_list:
        return URLValidationResult(
            is_valid=False,
            url=url,
            error="Parametro 'id' mancante nell'URL"
        )
    
    video_id = video_id_list[0]
    
    # Estrai referrer e referrerScenario se presenti
    referrer_list = query_params.get("referrer", [])
    referrer = referrer_list[0] if referrer_list else None
    
    referrer_scenario_list = query_params.get("referrerScenario", [])
    referrer_scenario = referrer_scenario_list[0] if referrer_scenario_list else None
    
    return URLValidationResult(
        is_valid=True,
        url=url,
        video_id=video_id,
        referrer=referrer,
        referrer_scenario=referrer_scenario
    )


def validate_url_or_raise(url: str) -> URLValidationResult:
    """
    Valida URL e solleva eccezione se non valido.
    
    Args:
        url: URL da validare
        
    Returns:
        URLValidationResult se valido
        
    Raises:
        ValidationError: se l'URL non è valido
    """
    result = validate_sharepoint_url(url)
    if not result.is_valid:
        raise ValidationError(
            code=ErrorCode.FAILED_URL_INVALID,
            message=getattr(ErrorCode, 'FAILED_URL_INVALID').value if hasattr(ErrorCode, 'FAILED_URL_INVALID') else "URL non valido",
            details=result.error
        )
    return result
