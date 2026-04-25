# SharePoint Video Downloader

Download di video da SharePoint/Microsoft Stream con **garanzia audio**.

## Caratteristiche

- 🎬 Download video da URL `stream.aspx` SharePoint/Stream
- 🔐 Autenticazione tramite cookie Netscape (Microsoft 365)
- 🔊 **Garanzia audio**: verifica che il file finale contenga traccia audio
- 🔄 **Fallback automatico**: strategia multi-selector in caso di fallimento
- 🛠️ Supporto merge audio/video separati con FFmpeg
- 📋 Probe formati disponibili prima del download
- 📝 Logging strutturato per troubleshooting

## Requisiti

- Python 3.9+
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- [FFmpeg](https://ffmpeg.org/) + ffprobe (per merge e validazione)

### Installazione dipendenze Python

```bash
pip install -r requirements.txt
```

### Installazione yt-dlp

```bash
# Con pip
pip install yt-dlp

# Oppure scarica il binario da https://github.com/yt-dlp/yt-dlp/releases
```

### Installazione FFmpeg

```bash
# Windows (con winget)
winget install ffmpeg

# Linux
sudo apt install ffmpeg

# macOS
brew install ffmpeg
```

## Utilizzo

### GUI (Interfaccia Grafica)

```bash
python main.py
```

Avvia l'interfaccia grafica con:
- Campo URL SharePoint
- Selezione file cookie
- Percorso output
- Preset formato (safe/mp4/custom)
- Verifica automatica binari
- Log live delle operazioni

### CLI (Riga di Comando)

```bash
# Download base
python main.py download \
  --sharepoint-url "https://tenant.sharepoint.com/_layouts/15/stream.aspx?id=..." \
  --cookies cookies.txt \
  --output video.mp4

# Con preset MP4
python main.py download -u "..." -c cookies.txt -o video.mp4 --format-preset mp4

# Solo analisi formati (senza download)
python main.py probe -u "..." -c cookies.txt

# Verifica binari installati
python main.py check

# Modalità dry-run (probe senza download)
python main.py download -u "..." -c cookies.txt -o out/ --dry-run
```

### Argomenti CLI

| Argomento | Descrizione |
|-----------|-------------|
| `--sharepoint-url`, `-u` | URL SharePoint/Stream (obbligatorio) |
| `--cookies`, `-c` | File cookie Netscape (obbligatorio) |
| `--output`, `-o` | Percorso output (obbligatorio) |
| `--format-preset`, `-f` | Preset: `safe`, `mp4`, `custom`, `probe-only` (default: `safe`) |
| `--format-selector` | Selector yt-dlp custom (solo per preset=custom) |
| `--yt-dlp-path` | Path personalizzato a yt-dlp |
| `--ffmpeg-path` | Path personalizzato a FFmpeg |
| `--verify-audio` | Verifica audio finale (default: true) |
| `--write-log` | Scrivi log audit (default: true) |
| `--dry-run` | Solo probe, nessun download |

## Preset Formato

| Preset | Selector | Descrizione |
|--------|----------|-------------|
| `safe` | `bestvideo+bestaudio/best` | **Default** - massima probabilità audio |
| `mp4` | `bestvideo[ext=mp4]+bestaudio[ext=m4a]/...` | Preferisce formati MP4/M4A |
| `custom` | Specificato dall'utente | Selector personalizzato |
| `probe-only` | - | Solo analisi, nessun download |

## Codici Errore

| Codice | Significato |
|--------|-------------|
| `SUCCESS` | Download completato |
| `SUCCESS_WITH_FALLBACK` | Download con strategia fallback |
| `FAILED_AUTH` | Cookie invalidi o scaduti |
| `FAILED_YTDLP_NOT_FOUND` | yt-dlp non trovato |
| `FAILED_FFMPEG_NOT_FOUND` | FFmpeg assente per merge |
| `FAILED_FORMAT` | Formato non disponibile |
| `FAILED_MERGE` | Merge audio/video fallito |
| `FAILED_AUDIO_VALIDATION` | File senza traccia audio |
| `FAILED_NETWORK` | Errore di rete |

## Come Ottenere i Cookie

### Browser (Estensione)

1. Installa estensione "EditThisCookie" o simile
2. Accedi a SharePoint/Stream nel browser
3. Esporta i cookie in formato Netscape
4. Salva il file (es. `cookies.txt`)

### Formato Cookie Netscape

```
# Netscape HTTP Cookie File
.domain.com	TRUE	/	TRUE	1893456000	rtFa	xxx
.domain.com	TRUE	/	TRUE	1893456000	FedAuth	yyy
```

**Importante**: Il file deve contenere `rtFa` e/o `FedAuth` per l'autenticazione Microsoft 365.

## Struttura Progetto

```
sharepoint_video_downloader/
├── main.py                 # Entry point
├── cli.py                  # Interfaccia CLI (typer)
├── gui.py                  # Interfaccia GUI (customtkinter)
├── config.py               # Configurazione
├── errors.py               # Codici errore
├── requirements.txt        # Dipendenze
├── core/
│   ├── binary_resolver.py  # Rilevamento binari
│   ├── format_probe.py     # Probe formati
│   ├── download_planner.py # Strategia audio-safe
│   ├── download_executor.py# Download yt-dlp
│   └── media_validator.py # Validazione ffprobe
└── validators/
    ├── url_validator.py    # Validazione URL
    └── cookie_validator.py # Validazione cookie
```

## Sicurezza

- I cookie sono trattati come secret
- Il contenuto dei cookie non viene mai loggato
- Solo l'hash SHA256 del file cookie viene registrato
- Log strutturato per audit senza dati sensibili

## Troubleshooting

### yt-dlp non trovato

```bash
# Verifica installazione
python main.py check
```

### FFmpeg non disponibile

Il download funziona comunque se esiste un formato muxato (`best`), altrimenti fallisce.

### Cookie non validi

- Verifica che i cookie siano del dominio corretto
- Verifica che non siano scaduti
- Esporta nuovamente i cookie dal browser

### File senza audio

L'app verifica automaticamente la presenza di traccia audio dopo il download. Se manca, prova con `--format-preset safe` o `--format-preset mp4`.

## Licenza

MIT License

## Riferimenti

- [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- [FFmpeg](https://ffmpeg.org/)
- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter)
- [Typer](https://typer.tiangolo.com/)
