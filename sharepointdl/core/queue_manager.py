"""Gestione coda download multipli."""
import json
import threading
import logging
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path
from typing import Optional, Callable, List
from datetime import datetime

from config import config

logger = logging.getLogger(__name__)


class JobStatus(Enum):
    """Stato di un job."""
    PENDING = "pending"
    DOWNLOADING = "downloading"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class DownloadJob:
    """Job di download."""
    id: str
    url: str
    status: JobStatus = JobStatus.PENDING
    progress: float = 0.0
    output_path: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str = ""
    completed_at: Optional[str] = None
    retry_count: int = 0
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
        if isinstance(self.status, str):
            self.status = JobStatus(self.status)
    
    def to_dict(self) -> dict:
        """Converte in dizionario."""
        data = asdict(self)
        data['status'] = self.status.value
        return data
    
    @classmethod
    def from_dict(cls, data: dict) -> 'DownloadJob':
        """Crea da dizionario."""
        return cls(**data)


class DownloadQueue:
    """Gestisce la coda di download."""
    
    def __init__(self, queue_file: Optional[str] = None):
        self.jobs: List[DownloadJob] = []
        self.current_index: int = -1
        self.is_running: bool = False
        self.is_paused: bool = False
        self._lock = threading.Lock()
        
        if queue_file is None:
            queue_file = str(config.DOWNLOADS_DIR / "queue.json")
        self.queue_file = Path(queue_file)
    
    def add_job(self, url: str) -> DownloadJob:
        """Aggiunge un job alla coda."""
        job = DownloadJob(
            id=f"job_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}",
            url=url
        )
        with self._lock:
            self.jobs.append(job)
            self._save_queue()
        logger.info(f"Aggiunto job: {job.id} - {url}")
        return job
    
    def add_jobs(self, urls: List[str]) -> List[DownloadJob]:
        """Aggiunge multiple jobs."""
        jobs = []
        for url in urls:
            job = self.add_job(url)
            jobs.append(job)
        return jobs
    
    def remove_job(self, job_id: str) -> bool:
        """Rimuove un job dalla coda."""
        with self._lock:
            for i, job in enumerate(self.jobs):
                if job.id == job_id:
                    self.jobs.pop(i)
                    self._save_queue()
                    return True
            return False
    
    def get_next_pending(self) -> Optional[DownloadJob]:
        """Ottiene il prossimo job pending."""
        with self._lock:
            for job in self.jobs:
                if job.status == JobStatus.PENDING:
                    return job
            return None
    
    def get_current(self) -> Optional[DownloadJob]:
        """Ottiene il job attualmente in download."""
        with self._lock:
            if 0 <= self.current_index < len(self.jobs):
                job = self.jobs[self.current_index]
                if job.status == JobStatus.DOWNLOADING:
                    return job
            return None
    
    def start_next(self) -> Optional[DownloadJob]:
        """Avvia il prossimo job."""
        with self._lock:
            job = self.get_next_pending()
            if job:
                job.status = JobStatus.DOWNLOADING
                self.current_index = self.jobs.index(job)
                self._save_queue()
                logger.info(f"Avvio job: {job.id}")
                return job
            return None
    
    def update_progress(self, job_id: str, progress: float):
        """Aggiorna il progresso di un job."""
        with self._lock:
            for job in self.jobs:
                if job.id == job_id:
                    job.progress = progress
                    break
    
    def complete_job(self, job_id: str, output_path: str):
        """Marca un job come completato."""
        with self._lock:
            for job in self.jobs:
                if job.id == job_id:
                    job.status = JobStatus.COMPLETED
                    job.output_path = output_path
                    job.completed_at = datetime.now().isoformat()
                    job.progress = 100.0
                    self._save_queue()
                    logger.info(f"Job completato: {job.id} -> {output_path}")
                    break
    
    def fail_job(self, job_id: str, error: str):
        """Marca un job come fallito."""
        with self._lock:
            for job in self.jobs:
                if job.id == job_id:
                    job.status = JobStatus.FAILED
                    job.error_message = error
                    job.completed_at = datetime.now().isoformat()
                    self._save_queue()
                    logger.error(f"Job fallito: {job.id} - {error}")
                    break
    
    def retry_job(self, job_id: str) -> bool:
        """Riprova un job fallito."""
        with self._lock:
            for job in self.jobs:
                if job.id == job_id and job.status == JobStatus.FAILED:
                    if job.retry_count < 3:
                        job.status = JobStatus.PENDING
                        job.retry_count += 1
                        job.error_message = None
                        self._save_queue()
                        logger.info(f"Job riprogrammato per retry: {job.id} (tentativo {job.retry_count})")
                        return True
                    else:
                        logger.warning(f"Job superato max retry: {job.id}")
                        return False
            return False
    
    def cancel_job(self, job_id: str) -> bool:
        """Annulla un job in corso."""
        with self._lock:
            for job in self.jobs:
                if job.id == job_id:
                    if job.status == JobStatus.DOWNLOADING:
                        job.status = JobStatus.CANCELLED
                        job.completed_at = datetime.now().isoformat()
                        job.error_message = "Annullato dall'utente"
                        self._save_queue()
                        logger.info(f"Job annullato: {job.id}")
                        return True
                    elif job.status == JobStatus.PENDING:
                        job.status = JobStatus.CANCELLED
                        job.completed_at = datetime.now().isoformat()
                        job.error_message = "Annullato prima dell'avvio"
                        self._save_queue()
                        logger.info(f"Job rimosso dalla coda: {job.id}")
                        return True
            return False
    
    def clear_completed(self):
        """Rimuove i job completati."""
        with self._lock:
            self.jobs = [j for j in self.jobs if j.status != JobStatus.COMPLETED]
            self._save_queue()
    
    def clear_all(self):
        """Rimuove tutti i job."""
        with self._lock:
            self.jobs.clear()
            self.current_index = -1
            self._save_queue()
    
    def get_stats(self) -> dict:
        """Restituisce statistiche coda."""
        with self._lock:
            return {
                "total": len(self.jobs),
                "pending": sum(1 for j in self.jobs if j.status == JobStatus.PENDING),
                "downloading": sum(1 for j in self.jobs if j.status == JobStatus.DOWNLOADING),
                "completed": sum(1 for j in self.jobs if j.status == JobStatus.COMPLETED),
                "failed": sum(1 for j in self.jobs if j.status == JobStatus.FAILED),
            }
    
    def _save_queue(self):
        """Salva la coda su file."""
        try:
            self.queue_file.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "jobs": [j.to_dict() for j in self.jobs],
                "current_index": self.current_index
            }
            with open(self.queue_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Errore salvataggio coda: {e}")
    
    def load_queue(self) -> bool:
        """Carica la coda da file."""
        if not self.queue_file.exists():
            return False
        try:
            with open(self.queue_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.jobs = [DownloadJob.from_dict(j) for j in data.get('jobs', [])]
            self.current_index = data.get('current_index', -1)
            # Reset stati downloading a pending
            for job in self.jobs:
                if job.status == JobStatus.DOWNLOADING:
                    job.status = JobStatus.PENDING
            logger.info(f"Coda caricata: {len(self.jobs)} job")
            return True
        except Exception as e:
            logger.error(f"Errore caricamento coda: {e}")
            return False
    
    def export_results(self, output_file: str) -> bool:
        """Esporta i risultati su CSV."""
        try:
            import csv
            with open(output_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['ID', 'URL', 'Status', 'Output', 'Error', 'Created', 'Completed'])
                for job in self.jobs:
                    writer.writerow([
                        job.id,
                        job.url,
                        job.status.value,
                        job.output_path or '',
                        job.error_message or '',
                        job.created_at,
                        job.completed_at or ''
                    ])
            logger.info(f"Risultati esportati: {output_file}")
            return True
        except Exception as e:
            logger.error(f"Errore export: {e}")
            return False
