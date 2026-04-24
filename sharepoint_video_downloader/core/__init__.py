"""Core package."""
from core.binary_resolver import (
    resolve_binaries,
    find_binary,
    BinaryInfo,
    BinaryResolverResult,
)
from core.format_probe import (
    probe_formats,
    probe_formats_safe,
    FormatInfo,
    FormatProbeResult,
)
from core.download_planner import (
    plan_download,
    get_fallback_chain,
    analyze_probe_result,
    format_probe_summary,
    DownloadPlan,
)
from core.download_executor import (
    execute_download,
    execute_download_with_fallback,
    execute_download_with_progress,
    parse_progress_line,
    DownloadProgress,
    DownloadResult,
)
from core.media_validator import (
    validate_media_audio,
    validate_media_complete,
    validate_audio_safe,
    AudioValidationResult,
    MediaValidationResult,
)
from core.queue_manager import (
    DownloadQueue,
    DownloadJob,
    JobStatus,
)

__all__ = [
    # binary_resolver
    "resolve_binaries",
    "find_binary",
    "BinaryInfo",
    "BinaryResolverResult",
    # format_probe
    "probe_formats",
    "probe_formats_safe",
    "FormatInfo",
    "FormatProbeResult",
    # download_planner
    "plan_download",
    "get_fallback_chain",
    "analyze_probe_result",
    "format_probe_summary",
    "DownloadPlan",
    # download_executor
    "execute_download",
    "execute_download_with_fallback",
    "DownloadResult",
    # media_validator
    "validate_media_audio",
    "validate_media_complete",
    "validate_audio_safe",
    "AudioValidationResult",
    "MediaValidationResult",
    # queue_manager
    "DownloadQueue",
    "DownloadJob",
    "JobStatus",
]
