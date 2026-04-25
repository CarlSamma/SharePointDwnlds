"""Interfaccia GUI per SharePoint Video Downloader."""
import sys
import threading
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional
import customtkinter as ctk
from tkinter import filedialog, messagebox

# Import progetto
from config import config, ensure_directories
from errors import ErrorCode, AppError
from validators import validate_sharepoint_url, validate_cookie_file
from core import (
    resolve_binaries,
    probe_formats,
    plan_download,
    execute_download_with_fallback,
    execute_download_with_progress,
    validate_media_complete,
    format_probe_summary,
    FormatInfo,
    DownloadProgress,
    DownloadQueue,
    JobStatus,
)

# Configura customtkinter
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class LogTextBox(ctk.CTkTextbox):
    """Textbox per log con auto-scroll."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._write_lock = threading.Lock()
    
    def write(self, message: str):
        """Scrive un messaggio nel log."""
        with self._write_lock:
            self.configure(state="normal")
            timestamp = datetime.now().strftime("%H:%M:%S")
            self.insert("end", f"[{timestamp}] {message}\n")
            self.see("end")
            self.configure(state="disabled")
    
    def clear(self):
        """Pulisce il log."""
        with self._write_lock:
            self.configure(state="normal")
            self.delete("1.0", "end")
            self.configure(state="disabled")


class SharePointDownloaderGUI(ctk.CTk):
    """GUI principale dell'applicazione."""
    
    def __init__(self):
        super().__init__()
        
        self.title("SharePoint Video Downloader")
        self.geometry("1000x850")
        
        # Variabili di stato
        self.url_var = ctk.StringVar()
        self.cookie_path_var = ctk.StringVar()
        self.output_path_var = ctk.StringVar()
        self.preset_var = ctk.StringVar(value="safe")
        self.custom_selector_var = ctk.StringVar()
        self.ytdlp_path_var = ctk.StringVar()
        self.ffmpeg_path_var = ctk.StringVar()
        self.verify_audio_var = ctk.BooleanVar(value=True)
        
        # Selettori qualità
        self.video_quality_var = ctk.StringVar(value="best")
        self.audio_quality_var = ctk.StringVar(value="best")
        self.available_video_qualities = []
        self.available_audio_qualities = []
        
        # Stato binari
        self.ytdlp_available = False
        self.ffmpeg_available = False
        self.binaries = None
        
        # Probe result cache
        self.last_probe_result = None
        
        # Download queue
        self.download_queue = DownloadQueue()
        
        # Cancellation support
        self._cancel_event = threading.Event()
        self._is_downloading = False
        
        # Log
        self.logger = logging.getLogger(__name__)
        
        self._setup_ui()
        self._check_binaries()
    
    def _setup_ui(self):
        """Configura l'interfaccia grafica."""
        
        # Main container
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        # === Sezione Input ===
        input_frame = ctk.CTkFrame(main_frame)
        input_frame.pack(fill="x", padx=5, pady=5)
        
        # URL
        url_label = ctk.CTkLabel(input_frame, text="URL SharePoint/Stream:")
        url_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        url_entry = ctk.CTkEntry(input_frame, textvariable=self.url_var, placeholder_text="https://.../_layouts/15/stream.aspx?id=...")
        url_entry.pack(fill="x", padx=5, pady=5)
        
        # Cookie file
        cookie_label = ctk.CTkLabel(input_frame, text="File Cookie (Netscape):")
        cookie_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        cookie_frame = ctk.CTkFrame(input_frame, fg_color="transparent")
        cookie_frame.pack(fill="x", padx=5, pady=5)
        
        cookie_entry = ctk.CTkEntry(cookie_frame, textvariable=self.cookie_path_var)
        cookie_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        
        cookie_btn = ctk.CTkButton(cookie_frame, text="Sfoglia...", width=80, command=self._browse_cookie)
        cookie_btn.pack(side="right")
        
        # Output
        output_label = ctk.CTkLabel(input_frame, text="Percorso Output:")
        output_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        output_frame = ctk.CTkFrame(input_frame, fg_color="transparent")
        output_frame.pack(fill="x", padx=5, pady=5)
        
        output_entry = ctk.CTkEntry(output_frame, textvariable=self.output_path_var)
        output_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        
        output_btn = ctk.CTkButton(output_frame, text="Sfoglia...", width=80, command=self._browse_output)
        output_btn.pack(side="right")
        
        # === Sezione Formato ===
        format_frame = ctk.CTkFrame(main_frame)
        format_frame.pack(fill="x", padx=5, pady=5)
        
        preset_label = ctk.CTkLabel(format_frame, text="Preset Formato:")
        preset_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        preset_selector = ctk.CTkOptionMenu(
            format_frame,
            values=["safe", "mp4", "custom", "probe-only"],
            variable=self.preset_var,
            command=self._on_preset_change
        )
        preset_selector.pack(fill="x", padx=5, pady=5)
        
        # Custom selector
        self.custom_selector_label = ctk.CTkLabel(format_frame, text="Format Selector (custom):")
        self.custom_selector_label.pack(anchor="w", padx=5, pady=(5, 0))
        self.custom_selector_label.pack_forget()
        
        self.custom_selector_entry = ctk.CTkEntry(format_frame, textvariable=self.custom_selector_var, placeholder_text="bestvideo+bestaudio/best")
        self.custom_selector_entry.pack(fill="x", padx=5, pady=5)
        self.custom_selector_entry.pack_forget()
        
        # Verify audio
        verify_check = ctk.CTkCheckBox(format_frame, text="Verifica audio finale", variable=self.verify_audio_var)
        verify_check.pack(anchor="w", padx=5, pady=5)
        
        # === Selettori Qualità (dopo probe) ===
        quality_frame = ctk.CTkFrame(main_frame)
        quality_frame.pack(fill="x", padx=5, pady=5)
        
        quality_label = ctk.CTkLabel(quality_frame, text="Selezione Qualità:", font=("Arial", 11, "bold"))
        quality_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        # Video quality
        video_quality_row = ctk.CTkFrame(quality_frame, fg_color="transparent")
        video_quality_row.pack(fill="x", padx=5, pady=2)
        
        video_quality_label = ctk.CTkLabel(video_quality_row, text="Video:", width=80, anchor="w")
        video_quality_label.pack(side="left")
        
        self.video_quality_menu = ctk.CTkOptionMenu(
            video_quality_row,
            values=["best", "1080p", "720p", "480p", "360p"],
            variable=self.video_quality_var,
            width=120
        )
        self.video_quality_menu.pack(side="left", padx=5)
        
        # Audio quality
        audio_quality_row = ctk.CTkFrame(quality_frame, fg_color="transparent")
        audio_quality_row.pack(fill="x", padx=5, pady=2)
        
        audio_quality_label = ctk.CTkLabel(audio_quality_row, text="Audio:", width=80, anchor="w")
        audio_quality_label.pack(side="left")
        
        self.audio_quality_menu = ctk.CTkOptionMenu(
            audio_quality_row,
            values=["best", "320kbps", "192kbps", "128kbps", "96kbps"],
            variable=self.audio_quality_var,
            width=120
        )
        self.audio_quality_menu.pack(side="left", padx=5)
        
        quality_note = ctk.CTkLabel(quality_frame, text="💡 Usa 'Analizza' per vedere i formati disponibili", text_color="gray", font=("Arial", 9))
        quality_note.pack(anchor="w", padx=5, pady=(0, 5))
        
        # === Sezione Progresso ===
        progress_frame = ctk.CTkFrame(main_frame)
        progress_frame.pack(fill="x", padx=5, pady=5)
        
        self.progress_label = ctk.CTkLabel(progress_frame, text="Progresso:", anchor="w")
        self.progress_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        self.progress_bar = ctk.CTkProgressBar(progress_frame, height=20)
        self.progress_bar.pack(fill="x", padx=5, pady=5)
        self.progress_bar.set(0)
        
        self.progress_info = ctk.CTkLabel(progress_frame, text="", anchor="w", font=("Arial", 10))
        self.progress_info.pack(anchor="w", padx=5, pady=(0, 5))
        
        # === Sezione Binari ===
        binaries_frame = ctk.CTkFrame(main_frame)
        binaries_frame.pack(fill="x", padx=5, pady=5)
        
        binaries_label = ctk.CTkLabel(binaries_frame, text="Stato Binari:")
        binaries_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        self.ytdlp_status = ctk.CTkLabel(binaries_frame, text="yt-dlp: Checking...", anchor="w")
        self.ytdlp_status.pack(fill="x", padx=5, pady=2)
        
        self.ffmpeg_status = ctk.CTkLabel(binaries_frame, text="ffmpeg: Checking...", anchor="w")
        self.ffmpeg_status.pack(fill="x", padx=5, pady=2)
        
        # Paths configurabili
        paths_frame = ctk.CTkFrame(binaries_frame)
        paths_frame.pack(fill="x", padx=5, pady=5)
        
        ytdlp_path_label = ctk.CTkLabel(paths_frame, text="yt-dlp path:")
        ytdlp_path_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        ytdlp_path_row = ctk.CTkFrame(paths_frame, fg_color="transparent")
        ytdlp_path_row.pack(fill="x", padx=5, pady=2)
        
        ytdlp_path_entry = ctk.CTkEntry(ytdlp_path_row, textvariable=self.ytdlp_path_var, placeholder_text="(auto)")
        ytdlp_path_entry.pack(side="left", fill="x", expand=True)
        
        ytdlp_refresh_btn = ctk.CTkButton(ytdlp_path_row, text="↻", width=30, command=self._check_binaries)
        ytdlp_refresh_btn.pack(side="right", padx=(5, 0))
        
        # === Sezione Pulsanti (prima del log) ===
        buttons_frame = ctk.CTkFrame(main_frame)
        buttons_frame.pack(fill="x", padx=5, pady=5)
        
        self.probe_btn = ctk.CTkButton(buttons_frame, text="🔍 Analizza", command=self._on_probe, width=120, height=40, font=("Arial", 12))
        self.probe_btn.pack(side="left", padx=10)
        
        self.download_btn = ctk.CTkButton(buttons_frame, text="⬇️ Download", command=self._on_download, fg_color="green", hover_color="darkgreen", width=120, height=40, font=("Arial", 12))
        self.download_btn.pack(side="left", padx=10)
        
        self.cancel_btn = ctk.CTkButton(buttons_frame, text="⏹️ Annulla", command=self._on_cancel, fg_color="red", hover_color="darkred", width=100, height=40, font=("Arial", 12), state="disabled")
        self.cancel_btn.pack(side="left", padx=10)
        
        # Pulsanti coda
        add_queue_btn = ctk.CTkButton(buttons_frame, text="📋 + Coda", command=self._on_add_to_queue, width=100, height=40)
        add_queue_btn.pack(side="left", padx=10)
        
        start_queue_btn = ctk.CTkButton(buttons_frame, text="▶️ Avvia Coda", command=self._on_start_queue, fg_color="orange", hover_color="darkorange", width=100, height=40)
        start_queue_btn.pack(side="left", padx=10)
        
        clear_btn = ctk.CTkButton(buttons_frame, text="🗑️ Pulisci", command=self._on_clear, width=100, height=40)
        clear_btn.pack(side="right", padx=10)
        
        # === Sezione Risultato ===
        result_frame = ctk.CTkFrame(main_frame)
        result_frame.pack(fill="x", padx=5, pady=5)
        
        self.result_label = ctk.CTkLabel(result_frame, text="", font=("Arial", 12, "bold"))
        self.result_label.pack(pady=5)
        
        self.result_detail = ctk.CTkLabel(result_frame, text="", wraplength=800)
        self.result_detail.pack(pady=2)
        
        # === Sezione Log ===
        log_label = ctk.CTkLabel(main_frame, text="Log Operazioni:")
        log_label.pack(anchor="w", padx=5, pady=(5, 0))
        
        self.log_text = LogTextBox(main_frame, height=100, state="disabled")
        self.log_text.pack(fill="both", expand=True, padx=5, pady=5)
    
    def _on_preset_change(self, preset: str):
        """Gestisce cambio preset."""
        if preset == "custom":
            self.custom_selector_label.pack(anchor="w", padx=5, pady=(5, 0))
            self.custom_selector_entry.pack(fill="x", padx=5, pady=5)
        else:
            self.custom_selector_label.pack_forget()
            self.custom_selector_entry.pack_forget()
    
    def _browse_cookie(self):
        """Apre dialog per selezionare file cookie."""
        path = filedialog.askopenfilename(
            title="Seleziona file cookie",
            filetypes=[("Cookie files", "*.txt"), ("All files", "*.*")]
        )
        if path:
            self.cookie_path_var.set(path)
    
    def _browse_output(self):
        """Apre dialog per selezionare percorso output."""
        path = filedialog.askdirectory(title="Seleziona cartella output")
        if path:
            self.output_path_var.set(path)
    
    def _check_binaries(self):
        """Verifica disponibilità binari."""
        self.log("Verifica binari...")
        
        try:
            ytdlp_path = self.ytdlp_path_var.get() or None
            ffmpeg_path = self.ffmpeg_path_var.get() or None
            
            self.binaries = resolve_binaries(ytdlp_path, ffmpeg_path)
            
            # yt-dlp
            self.ytdlp_available = self.binaries.ytdlp.available
            if self.ytdlp_available:
                self.ytdlp_status.configure(
                    text=f"✅ yt-dlp: {self.binaries.ytdlp.path}",
                    text_color="green"
                )
            else:
                self.ytdlp_status.configure(text="❌ yt-dlp: Non trovato", text_color="red")
            
            # ffmpeg
            self.ffmpeg_available = self.binaries.ffmpeg.available
            if self.ffmpeg_available:
                self.ffmpeg_status.configure(
                    text=f"✅ ffmpeg: {self.binaries.ffmpeg.path}",
                    text_color="green"
                )
            else:
                self.ffmpeg_status.configure(
                    text="⚠️ ffmpeg: Non trovato (merge non disponibile)",
                    text_color="yellow"
                )
            
            self.log("Binari verificati")
            
        except AppError as e:
            self.ytdlp_status.configure(text=f"❌ yt-dlp: {e}", text_color="red")
            self.log(f"Errore verifica binari: {e}", "error")
    
    def _validate_inputs(self) -> tuple[bool, str]:
        """Valida gli input. Ritorna (valido, messaggio_errore)."""
        # URL
        url = self.url_var.get().strip()
        if not url:
            return False, "URL non specificato"
        
        url_result = validate_sharepoint_url(url)
        if not url_result.is_valid:
            return False, f"URL non valido: {url_result.error}"
        
        # Cookie
        cookie = self.cookie_path_var.get().strip()
        if not cookie:
            return False, "File cookie non specificato"
        
        cookie_result = validate_cookie_file(cookie, debug=True)
        if not cookie_result.is_valid:
            error_msg = f"Cookie non valido: {cookie_result.error}"
            # Aggiungi dettagli se disponibili
            if cookie_result.found_cookies:
                error_msg += f"\nCookie trovati ({len(cookie_result.found_cookies)}): {', '.join(cookie_result.found_cookies[:10])}"
                if len(cookie_result.found_cookies) > 10:
                    error_msg += f" ... e altri {len(cookie_result.found_cookies) - 10}"
            return False, error_msg
        
        # Output
        output = self.output_path_var.get().strip()
        if not output:
            return False, "Percorso output non specificato"
        
        # Preset
        preset = self.preset_var.get()
        if preset == "custom" and not self.custom_selector_var.get().strip():
            return False, "Selector personalizzato non specificato"
        
        return True, ""
    
    def _run_in_thread(self, func, *args):
        """Esegue una funzione in un thread separato."""
        def thread_target():
            try:
                func(*args)
            except Exception as e:
                self.log(f"Errore: {e}", "error")
                self._set_download_state(False)
        
        thread = threading.Thread(target=thread_target)
        thread.daemon = True
        thread.start()
    
    def _on_probe(self):
        """Gestisce click su Analizza."""
        valid, error = self._validate_inputs()
        if not valid:
            messagebox.showerror("Errore", error)
            return
        
        self.log("=" * 40)
        self.log("Avvio analisi formati...")
        
        # Disabilita pulsanti durante operazione
        self.probe_btn.configure(state="disabled")
        self.download_btn.configure(state="disabled")
        
        self._run_in_thread(self._do_probe)
    
    def _do_probe(self):
        """Esegue il probe (in thread)."""
        try:
            url = self.url_var.get().strip()
            cookie = self.cookie_path_var.get().strip()
            
            self.log(f"URL: {url[:60]}...")
            self.log("Probe in corso...")
            
            probe_result = probe_formats(
                url=url,
                cookie_file=cookie,
                ytdlp_path=self.binaries.ytdlp.path
            )
            
            if probe_result.auth_failed:
                self.log("❌ Autenticazione fallita", "error")
                self._show_result("FAILED_AUTH", "Cookie scaduti o non validi")
                return
            
            if not probe_result.success:
                self.log(f"❌ Probe fallito: {probe_result.error_message}", "error")
                self._show_result("FAILED_PROBE", probe_result.error_message)
                return
            
            # Mostra riepilogo
            summary = format_probe_summary(probe_result)
            self.log(summary)
            
            # Analisi
            analysis = plan_download(
                probe=probe_result,
                preset=self.preset_var.get(),
                ffmpeg_info=self.binaries.ffmpeg,
                custom_selector=self.custom_selector_var.get() if self.preset_var.get() == "custom" else None
            )
            
            self.log(f"\n📋 Piano download:")
            self.log(f"   Selector: {analysis.primary_selector}")
            self.log(f"   Merge richiesto: {analysis.merge_required}")
            self.log(analysis.reason)
            
            if analysis.ffmpeg_required:
                self.log("⚠️ FFmpeg richiesto ma non disponibile!", "warning")
            
            # Aggiorna i menu qualità con le opzioni disponibili
            self._update_quality_menus(probe_result)
            
            self._show_result("PROBE_OK", summary)
            
        except Exception as e:
            self.log(f"❌ Errore: {e}", "error")
            self._show_result("ERROR", str(e))
        finally:
            self._set_download_state(True)
    
    def _update_quality_menus(self, probe_result):
        """Aggiorna i menu qualità basandosi sui formati disponibili."""
        video_heights = set()
        audio_bitrates = set()
        
        # Debug: mostra i primi 3 formati
        self.log(f"   Debug: analizzo {len(probe_result.formats)} formati...")
        
        for i, fmt in enumerate(probe_result.formats[:5]):
            self.log(f"      Formato {i}: height={fmt.height}, abr={fmt.abr}, tbr={fmt.tbr}, res={fmt.resolution}")
        
        for fmt in probe_result.formats:
            # Video height - prova diversi campi
            height = fmt.height
            if not height and fmt.resolution:
                # Prova a parsare dalla risoluzione (es: "1920x1080")
                res = fmt.resolution
                if 'x' in res:
                    try:
                        height = int(res.split('x')[1])
                    except:
                        pass
            
            if height:
                video_heights.add(int(height))
            
            # Audio bitrate - prova diversi campi
            abr = fmt.abr
            if not abr and fmt.tbr and not fmt.is_video:
                # Usa tbr per formati audio-only
                abr = fmt.tbr
            
            if abr:
                audio_bitrates.add(int(abr))
        
        # Costruisci lista risoluzioni video
        video_options = ["best"]
        if video_heights:
            sorted_heights = sorted(video_heights, reverse=True)
            for h in sorted_heights:
                if h <= 2160:
                    video_options.append(f"{h}p")
        
        # Costruisci lista bitrate audio
        audio_options = ["best"]
        if audio_bitrates:
            sorted_br = sorted(audio_bitrates, reverse=True)
            for br in sorted_br:
                if br >= 48:
                    audio_options.append(f"{br}kbps")
        
        # Aggiorna menu nel thread principale
        def update():
            self.video_quality_menu.configure(values=video_options)
            self.audio_quality_menu.configure(values=audio_options)
            self.video_quality_var.set("best")
            self.audio_quality_var.set("best")
            self.log(f"   Video disponibili: {video_options}")
            self.log(f"   Audio disponibili: {audio_options}")
        
        self.after(100, update)
    
    def _on_download(self):
        """Gestisce click su Download."""
        valid, error = self._validate_inputs()
        if not valid:
            messagebox.showerror("Errore", error)
            return
        
        if not self.ytdlp_available:
            messagebox.showerror("Errore", "yt-dlp non disponibile")
            return
        
        self.log("=" * 40)
        self.log("Avvio download...")
        
        # Disabilita pulsanti
        self._set_download_state(False)
        
        self._run_in_thread(self._do_download)
    
    def _build_quality_selectors(self) -> list:
        """Costruisce lista di selectors con fallback."""
        video_q = self.video_quality_var.get()
        audio_q = self.audio_quality_var.get()
        
        selectors = []
        
        # Video part
        if video_q == "best":
            video_part = "bestvideo"
        elif video_q.endswith("p"):
            height = video_q.replace("p", "")
            video_part = f"bestvideo[height<={height}]"
        else:
            video_part = "bestvideo"
        
        # Audio part
        if audio_q == "best":
            audio_part = "bestaudio"
        elif audio_q.endswith("kbps"):
            bitrate = audio_q.replace("kbps", "")
            audio_part = f"bestaudio[abr<={bitrate}]"
        else:
            audio_part = "bestaudio"
        
        # Prova prima la combinazione esatta
        selectors.append(f"{video_part}+{audio_part}")
        
        # Fallback: solo video con qualità richiesta
        selectors.append(video_part)
        
        # Fallback: solo audio con qualità richiesta
        selectors.append(audio_part)
        
        # Ultimo fallback: best overall
        selectors.append("bestvideo+bestaudio/best")
        
        return selectors
    
    def _do_download(self):
        """Esegue il download (in thread)."""
        try:
            url = self.url_var.get().strip()
            cookie = self.cookie_path_var.get().strip()
            output = self.output_path_var.get().strip()
            preset = self.preset_var.get()
            custom_selector = self.custom_selector_var.get().strip() if preset == "custom" else None
            
            self.log(f"URL: {url[:60]}...")
            self.log(f"Output: {output}")
            self.log(f"Preset: {preset}")
            
            # Probe
            self.log("1. Probe formati...")
            probe_result = probe_formats(url, cookie, self.binaries.ytdlp.path)
            
            if probe_result.auth_failed:
                self.log("❌ Autenticazione fallita", "error")
                self._show_result("FAILED_AUTH", "Cookie scaduti o non validi")
                return
            
            if not probe_result.success:
                self.log(f"❌ Probe fallito", "error")
                self._show_result("FAILED_PROBE", probe_result.error_message)
                return
            
            self.log(f"   Trovati {len(probe_result.formats)} formati")
            
            # Costruisci selectors con fallback
            selectors = self._build_quality_selectors()
            self.log(f"   Qualità: Video={self.video_quality_var.get()}, Audio={self.audio_quality_var.get()}")
            self.log(f"   Selectors: {selectors}")
            
            # Piano
            self.log("2. Download in corso...")
            
            # Download con fallback e progresso (con cancellazione)
            result = execute_download_with_fallback(
                url=url,
                cookie_file=cookie,
                ytdlp_path=self.binaries.ytdlp.path,
                output_path=output,
                selectors=selectors,
                ffmpeg_path=self.binaries.ffmpeg.path if self.binaries.ffmpeg.available else None,
                progress_callback=self._update_progress,
                cancel_event=self._cancel_event
            )
            
            # Check for cancellation (exit_code -2 = cancelled)
            if result.exit_code == -2:
                self.log("⚠️ Download annullato dall'utente", "warning")
                self._show_result("CANCELLED", "Download annullato")
                return
            
            if not result.success:
                self.log(f"❌ Download fallito: {result.error_message}", "error")
                self._show_result("FAILED_DOWNLOAD", result.error_message)
                return
            
            self.log(f"✅ Download completato: {result.output_path}")
            self.log(f"   Selector usato: {result.selector_used}")
            self.log(f"   Merge effettuato: {result.merge_performed}")
            
            # Validazione audio
            if self.verify_audio_var.get() and self.binaries.ffprobe.available:
                self.log("3. Verifica audio...")
                validation = validate_media_complete(
                    result.output_path,
                    self.binaries.ffprobe.path,
                    probe_result.duration
                )
                
                if validation.audio_validation and validation.audio_validation.has_audio:
                    self.log(
                        f"   ✅ Audio: {validation.audio_validation.codec}, "
                        f"{validation.audio_validation.audio_tracks} tracce"
                    )
                    self._show_result("SUCCESS", f"File: {result.output_path}")
                else:
                    self.log("❌ File senza traccia audio!", "error")
                    self._show_result("FAILED_AUDIO_VALIDATION", "Audio non trovato nel file")
            else:
                self._show_result("SUCCESS", f"File: {result.output_path}")
            
        except Exception as e:
            self.log(f"❌ Errore: {e}", "error")
            self._show_result("ERROR", str(e))
        finally:
            self._set_download_state(True)
    
    def _on_clear(self):
        """Pulisce i campi e il log."""
        self.url_var.set("")
        self.cookie_path_var.set("")
        self.output_path_var.set("")
        self.custom_selector_var.set("")
        self.video_quality_var.set("best")
        self.audio_quality_var.set("best")
        # Reset menu to default values
        self.video_quality_menu.configure(values=["best", "1080p", "720p", "480p", "360p"])
        self.audio_quality_menu.configure(values=["best", "320kbps", "192kbps", "128kbps", "96kbps"])
        self.log_text.clear()
        self.result_label.configure(text="")
        self.result_detail.configure(text="")
        self._show_result("", "")
    
    def _update_progress(self, progress: "DownloadProgress"):
        """Aggiorna la barra di progresso dal callback (thread-safe)."""
        def update():
            try:
                percent = progress.percent / 100.0
                self.progress_bar.set(percent)
                
                info_parts = []
                if progress.percent > 0:
                    info_parts.append(f"{progress.percent:.1f}%")
                if progress.speed:
                    info_parts.append(f"Velocità: {progress.speed}")
                if progress.eta:
                    info_parts.append(f"Tempo rimanente: {progress.eta}")
                
                self.progress_info.configure(text=" | ".join(info_parts) if info_parts else "")
            except Exception:
                pass
        
        # Schedula aggiornamento nel thread principale
        self.after(50, update)
    
    def _set_download_state(self, enabled: bool):
        """Abilita/disabilita i pulsanti."""
        state = "normal" if enabled else "disabled"
        self.probe_btn.configure(state=state)
        self.download_btn.configure(state=state)
        self.cancel_btn.configure(state="normal" if not enabled else "disabled")
        self._is_downloading = not enabled
        if enabled:
            self._cancel_event.clear()
            self.progress_bar.set(0)
            self.progress_info.configure(text="")
    
    def _show_result(self, status: str, detail: str):
        """Mostra il risultato dell'operazione."""
        colors = {
            "SUCCESS": ("green", "✅ SUCCESS"),
            "SUCCESS_WITH_FALLBACK": ("yellow", "⚠️ SUCCESS WITH FALLBACK"),
            "FAILED_AUTH": ("red", "❌ FAILED AUTH"),
            "FAILED_PROBE": ("red", "❌ FAILED PROBE"),
            "FAILED_DOWNLOAD": ("red", "❌ FAILED DOWNLOAD"),
            "FAILED_AUDIO_VALIDATION": ("red", "❌ FAILED AUDIO VALIDATION"),
            "PROBE_OK": ("cyan", "🔍 PROBE COMPLETATO"),
            "ERROR": ("red", "❌ ERRORE"),
            "CANCELLED": ("yellow", "⚠️ CANCELLATO"),
            "": ("gray", ""),
        }
        
        color, label = colors.get(status, ("gray", status))
        
        self.result_label.configure(text=label, text_color=color)
        self.result_detail.configure(text=detail, text_color=color)
    
    def log(self, message: str, level: str = "info"):
        """Scrive nel log della GUI."""
        self.log_text.write(message)
        getattr(self.logger, level)(message)
    
    def _on_cancel(self):
        """Annulla il download in corso."""
        if self._is_downloading:
            self.log("⏹️ Annullamento download in corso...")
            self._cancel_event.set()
    
    def _on_add_to_queue(self):
        """Aggiunge l'URL corrente alla coda."""
        valid, error = self._validate_inputs()
        if not valid:
            messagebox.showerror("Errore", error)
            return
        
        url = self.url_var.get().strip()
        job = self.download_queue.add_job(url)
        
        stats = self.download_queue.get_stats()
        self.log(f"📋 Job aggiunto alla coda: {url[:60]}...")
        self.log(f"   Coda: {stats['pending']} in attesa, {stats['total']} totali")
    
    def _on_start_queue(self):
        """Avvia l'elaborazione della coda."""
        stats = self.download_queue.get_stats()
        
        if stats['pending'] == 0:
            messagebox.showinfo("Coda Vuota", "Non ci sono job in coda da elaborare.")
            return
        
        if not self.ytdlp_available:
            messagebox.showerror("Errore", "yt-dlp non disponibile")
            return
        
        self.log("=" * 40)
        self.log(f"▶️ Avvio elaborazione coda ({stats['pending']} job)")
        
        self._set_download_state(False)
        self._run_in_thread(self._process_queue)
    
    def _process_queue(self):
        """Elabora la coda dei download."""
        while True:
            job = self.download_queue.start_next()
            if not job:
                stats = self.download_queue.get_stats()
                self.log(f"✅ Coda completata! Totali: {stats['total']}, Completati: {stats['completed']}, Falliti: {stats['failed']}")
                break
            
            self.log(f"\n--- Elaborazione: {job.url[:60]}... ---")
            
            try:
                # Esegue il download
                result = execute_download_with_fallback(
                    url=job.url,
                    cookie_file=self.cookie_path_var.get().strip(),
                    ytdlp_path=self.binaries.ytdlp.path,
                    output_path=self.output_path_var.get().strip(),
                    selectors=["bestvideo+bestaudio/best"],
                    ffmpeg_path=self.binaries.ffmpeg.path if self.binaries.ffmpeg.available else None,
                    progress_callback=self._update_progress
                )
                
                if result.success:
                    self.download_queue.complete_job(job.id, result.output_path or "")
                    self.log(f"✅ Completato: {result.output_path}")
                else:
                    self.download_queue.fail_job(job.id, result.error_message or "Errore sconosciuto")
                    self.log(f"❌ Fallito: {result.error_message}")
                    
            except Exception as e:
                self.download_queue.fail_job(job.id, str(e))
                self.log(f"❌ Errore: {e}")
        
        self._set_download_state(True)
    
    def _on_import_urls(self):
        """Importa URL da file."""
        path = filedialog.askopenfilename(
            title="Importa URL da file",
            filetypes=[("File text", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return
        
        try:
            with open(path, 'r', encoding='utf-8') as f:
                urls = [line.strip() for line in f if line.strip()]
            
            jobs = self.download_queue.add_jobs(urls)
            stats = self.download_queue.get_stats()
            self.log(f"📥 Importati {len(jobs)} URL da file")
            self.log(f"   Coda: {stats['pending']} in attesa, {stats['total']} totali")
            
        except Exception as e:
            messagebox.showerror("Errore Import", f"Impossibile importare file: {e}")
    
    def _on_export_results(self):
        """Esporta i risultati su CSV."""
        path = filedialog.asksaveasfilename(
            title="Esporta risultati",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if not path:
            return
        
        if self.download_queue.export_results(path):
            messagebox.showinfo("Esportazione", f"Risultati esportati in:\n{path}")
        else:
            messagebox.showerror("Errore", "Impossibile esportare risultati")


def main():
    """Entry point GUI."""
    ensure_directories()
    
    # Setup logging base
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )
    
    app = SharePointDownloaderGUI()
    app.mainloop()


if __name__ == "__main__":
    main()
