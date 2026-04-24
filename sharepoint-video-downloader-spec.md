# Specifica tecnica implementabile — Downloader video SharePoint/Stream con garanzia audio

## Obiettivo

Realizzare un'applicazione desktop o CLI per scaricare video da URL `stream.aspx` di SharePoint/Microsoft Stream autenticati tramite cookie Microsoft 365, con gestione robusta dei casi in cui audio e video siano pubblicati come stream separati DASH/HLS. L'obiettivo principale è evitare download silenziosi o file finali privi di traccia audio tramite una pipeline di selezione formato, merge e verifica post-download. [cite:2][cite:6]

## Contesto tecnico

Gli URL SharePoint/Stream del tipo `/_layouts/15/stream.aspx?id=...` non espongono semplicemente un file MP4 pubblico, ma un endpoint di riproduzione che richiede autenticazione valida tramite cookie di sessione Microsoft 365. Il downloader deve quindi lavorare con cookie esportati in formato Netscape e passarli a `yt-dlp`, che può usare tali credenziali per individuare il manifest di streaming e scaricare le risorse collegate. [cite:2]

Il rischio principale non riguarda l'accesso al video, ma la composizione dei formati: su SharePoint i profili DASH possono rappresentare qualità video separate, mentre l'audio può trovarsi in una traccia distinta. Per questo un selettore che punti solo a `dash-v720p/dash-v480p` non è sufficiente a garantire un output con audio. [cite:2][cite:6]

## Requisiti funzionali

### Input utente

L'applicazione deve supportare almeno i seguenti input:

- URL SharePoint/Stream completo, inclusi query parameter `id`, `referrer` e `referrerScenario`. [cite:2]
- File cookie in formato Netscape `.txt`. [cite:2]
- Percorso di output del file finale.
- Nome file finale opzionale.
- Preferenza formato: “sicuro”, “preferisci MP4”, “personalizzato”. [cite:6]
- Path esplicito a `yt-dlp` opzionale ma supportato, utile soprattutto su Windows e ambienti virtuali. [cite:2]
- Path esplicito a `ffmpeg` opzionale, se non rilevabile automaticamente. [cite:9]

### Output applicativo

L'applicazione deve produrre:

- Un file video finale scaricato, idealmente MP4 se compatibile con i flussi disponibili. [cite:6]
- Un log strutturato dell’operazione con indicazione di formati trovati, formato selezionato, presenza di FFmpeg, stato merge e verifica audio finale. [cite:6][cite:9]
- Un esito finale classificato come `SUCCESS`, `SUCCESS_WITH_FALLBACK`, `FAILED_AUTH`, `FAILED_FORMAT`, `FAILED_MERGE`, `FAILED_AUDIO_VALIDATION`.

### Funzioni principali

L’applicazione deve implementare queste funzioni:

1. Validazione URL SharePoint/Stream. [cite:2]
2. Validazione cookie file e controllo formato Netscape. [cite:2]
3. Rilevazione disponibilità `yt-dlp` e `ffmpeg`. [cite:2][cite:9]
4. Enumerazione formati disponibili prima del download. [cite:6][cite:18]
5. Strategia di selezione formati audio-safe. [cite:6]
6. Download con merge automatico quando audio e video sono separati. [cite:9]
7. Verifica finale che il file prodotto contenga almeno una traccia audio valida. [cite:9][cite:12]
8. Fallback automatico in caso di assenza audio o merge fallito. [cite:6][cite:9]

## Requisiti non funzionali

- Sistema operativo primario: Windows 10/11; compatibilità secondaria con Linux. [cite:2]
- Modalità supportate: CLI obbligatoria, GUI opzionale ma consigliata. [cite:2]
- Logging persistente su file locale.
- Nessuna dipendenza da browser embedding: i cookie vengono forniti come file esportato.
- Robustezza rispetto a cookie scaduti, file rimossi, formati non mergeabili e assenza di FFmpeg. [cite:2][cite:9]
- Tempi di risposta accettabili: verifica preliminare sotto 10 secondi in condizioni normali di rete; tempi di download dipendenti dalla dimensione del video.

## Architettura proposta

### Componenti

L’architettura minima consigliata è composta da:

- `ui_layer`: CLI e/o GUI.
- `input_validator`: validazione URL, path file, opzioni utente.
- `cookie_validator`: controllo che il file cookie sia presente, leggibile e in formato Netscape. [cite:2]
- `binary_resolver`: ricerca di `yt-dlp` e `ffmpeg` nei path configurati o nel PATH di sistema. [cite:2][cite:9]
- `format_probe`: invocazione di `yt-dlp --list-formats` o equivalente API per ottenere i formati disponibili. [cite:6][cite:18]
- `download_planner`: scelta del format selector più sicuro.
- `download_executor`: esecuzione download e merge.
- `media_validator`: verifica che il file finale contenga audio e abbia durata coerente.
- `retry_orchestrator`: gestione fallback e retry.
- `audit_logger`: log strutturato e leggibile per troubleshooting.

### Sequenza operativa

1. Acquisizione input utente.
2. Validazione URL e cookie.
3. Risoluzione binari `yt-dlp` e `ffmpeg`. [cite:2][cite:9]
4. Probe formati disponibili. [cite:6][cite:18]
5. Costruzione del piano download.
6. Download primario.
7. Merge, se necessario. [cite:9]
8. Verifica presenza audio.
9. Eventuale fallback automatico.
10. Scrittura log ed esito finale.

## Regole di validazione input

### URL SharePoint

L’URL deve essere accettato se:

- schema `https`;
- host contiene `sharepoint.com`;
- path contiene `/_layouts/15/stream.aspx`;
- query contiene `id=` valorizzato. [cite:2]

Controlli consigliati:

- non richiedere la presenza obbligatoria di `referrerScenario`, ma conservarlo se presente; [cite:2]
- supportare URL copiati direttamente dalla barra indirizzi del browser; [cite:2]
- rifiutare URL manifestamente non SharePoint con errore semantico.

### Cookie file

Il file cookie deve essere considerato valido se:

- esiste;
- è leggibile;
- contiene righe compatibili con Netscape cookie format;
- contiene almeno uno tra `rtFa` e `FedAuth`, idealmente entrambi. [cite:2]

Se il file manca di questi cookie, l’app deve mostrare un errore di autenticazione probabile, non un generico errore di parsing. [cite:2]

## Strategia audio-safe di selezione formato

### Principio generale

La selezione deve privilegiare sempre una combinazione che chieda esplicitamente video e audio, non un solo profilo video. La strategia primaria consigliata è `bestvideo+bestaudio/best`. [cite:6][cite:21]

### Preset obbligatori

#### Preset 1 — Sicuro predefinito

`bestvideo+bestaudio/best` [cite:6][cite:21]

Uso previsto:
- default di sistema;
- massima probabilità di ottenere audio presente;
- fallback a `best` se il sito espone già un formato combinato. [cite:6]

#### Preset 2 — Preferisci MP4

`bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best` [cite:6]

Uso previsto:
- quando l’utente desidera un output MP4 compatibile;
- se SharePoint espone componenti MP4/M4A separati, vengono fusi;
- se non disponibili, si ripiega su `best[ext=mp4]`, poi su `best`. [cite:6]

#### Preset 3 — Diagnostico

Modalità `list-formats` senza download per analisi tecnica dei formati disponibili. [cite:18][cite:20]

### Preset da evitare come default

Il selettore `dash-v720p/dash-v480p` non deve essere usato come default né presentato come scelta “sicura”, perché privilegia livelli qualità video e non garantisce la selezione di una traccia audio separata. [cite:2][cite:6]

## Gestione FFmpeg

FFmpeg deve essere considerato una dipendenza runtime essenziale per i casi in cui video e audio siano separati e debbano essere fusi in un file finale unico. Se FFmpeg non è disponibile, l’app deve bloccare i preset che implicano merge e degradare solo se un formato combinato `best` è realmente disponibile. [cite:9][cite:15]

### Regole implementative

- Verificare la disponibilità di `ffmpeg` all’avvio o prima del download. [cite:9]
- Esporre nel log il path effettivamente usato.
- Se `ffmpeg` manca e il planner seleziona `bestvideo+bestaudio`, interrompere con errore esplicito oppure tentare solo il fallback `best` se la probe conferma che contiene audio+video. [cite:6][cite:9]

## Algoritmo di download

### Fase 1 — Probe formati

Invocare `yt-dlp` in modalità interrogazione per ottenere l’elenco formati del video target. Questa fase serve a capire se:

- esistono stream video separati;
- esistono stream audio separati;
- esiste almeno un formato già muxato;
- è necessario FFmpeg per l’output desiderato. [cite:6][cite:18]

### Fase 2 — Pianificazione

Regole di pianificazione raccomandate:

- se esistono video-only e audio-only, usare preset sicuro o MP4-preferito; [cite:6]
- se esiste un formato muxato di qualità adeguata e FFmpeg non è disponibile, usare `best`; [cite:6][cite:9]
- se nessun audio format è visibile, segnalare rischio di contenuto non standard e tentare `best` con verifica finale rigorosa; [cite:6]
- se i cookie sono rifiutati, terminare con `FAILED_AUTH`. [cite:2]

### Fase 3 — Download principale

Il comando deve essere costruito con:

- URL originale;
- `--cookies <file>`; [cite:2]
- `-f <format-selector>`; [cite:6]
- `--merge-output-format mp4` quando appropriato; [cite:6][cite:9]
- eventuale `--ffmpeg-location <path>` se disponibile configurazione dedicata; [cite:9]
- output template sicuro e sanificato.

### Fase 4 — Verifica post-download

Terminato il download, l’app deve verificare che il file finale:

- esista;
- abbia dimensione maggiore di zero;
- contenga almeno una traccia audio;
- abbia durata plausibile rispetto al contenuto scaricato. [cite:9][cite:12]

La verifica può essere effettuata con `ffprobe` o con una libreria media equivalente. [cite:9]

## Regole di fallback

### Fallback raccomandato

Ordine di tentativi consigliato:

1. `bestvideo+bestaudio/best` [cite:6]
2. `bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best` oppure ordine inverso se la preferenza utente è MP4 [cite:6]
3. `best` con warning esplicito e verifica audio obbligatoria [cite:6]

### Trigger di fallback

Attivare fallback se si verifica uno dei seguenti eventi:

- merge fallito; [cite:9]
- file finale senza traccia audio; [cite:9][cite:12]
- combinazione di estensioni non supportata nel merge;
- errore “requested format is not available”. [cite:6]

Il numero massimo di retry raccomandato è 2 oltre il tentativo iniziale, per evitare loop e tempi eccessivi.

## Codici errore e messaggi

| Codice | Significato | Messaggio utente raccomandato |
|---|---|---|
| `FAILED_AUTH` | Cookie invalidi, scaduti o permessi assenti | Sessione Microsoft 365 non valida o permessi insufficienti sul video. [cite:2] |
| `FAILED_YTDLP_NOT_FOUND` | `yt-dlp` non risolto | Impossibile trovare yt-dlp. Configurare il path del binario. [cite:2] |
| `FAILED_FFMPEG_NOT_FOUND` | `ffmpeg` assente per merge richiesto | FFmpeg non disponibile: impossibile fondere audio e video separati. [cite:9] |
| `FAILED_FORMAT` | Formato richiesto non disponibile | Nessun formato compatibile trovato per il preset selezionato. [cite:6] |
| `FAILED_MERGE` | Merge audio/video fallito | Download effettuato ma unione audio/video non riuscita. [cite:9] |
| `FAILED_AUDIO_VALIDATION` | File finale privo di audio | Il file scaricato non contiene una traccia audio valida. [cite:9][cite:12] |
| `FAILED_NETWORK` | Errore di rete | Download interrotto per problema di rete o accesso remoto. |

## Logging e osservabilità

Ogni operazione deve produrre un log JSON Lines o testo strutturato con almeno questi campi:

- timestamp;
- correlation_id;
- URL host;
- hash o nome del file cookie, non il contenuto;
- preset richiesto;
- formato realmente selezionato;
- path di `yt-dlp` e `ffmpeg`;
- durata operazione;
- presenza audio finale true/false;
- esito finale.

Per ragioni di sicurezza il log non deve mai registrare cookie in chiaro né URL con token sensibili eventualmente aggiunti in futuro.

## Specifica CLI

### Interfaccia proposta

```bash
python app.py \
  --sharepoint-url "<URL>" \
  --cookies "cookies.txt" \
  --output "C:\\Video\\lezione.mp4" \
  --format-preset safe \
  --yt-dlp-path "C:\\path\\yt-dlp.exe" \
  --ffmpeg-path "C:\\path\\ffmpeg\\bin" \
  --verify-audio true \
  --write-log true
```

### Argomenti obbligatori

- `--sharepoint-url`
- `--cookies`
- `--output`

### Argomenti facoltativi

- `--format-preset` con valori `safe`, `mp4`, `custom`, `probe-only`
- `--format-selector` obbligatorio solo se `custom`
- `--yt-dlp-path`
- `--ffmpeg-path`
- `--verify-audio` default `true`
- `--write-log` default `true`
- `--dry-run` per verifiche senza download

### Mapping preset

| Preset | Selector |
|---|---|
| `safe` | `bestvideo+bestaudio/best` [cite:6] |
| `mp4` | `bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best` [cite:6] |
| `probe-only` | `--list-formats` / nessun download [cite:18] |

## Specifica GUI

### Campi principali

La GUI deve includere:

- campo URL;
- pulsante “usa URL corrente” se integrata con la sessione browser locale;
- selettore file cookie;
- selettore file output o cartella output;
- combo preset formato (`Sicuro`, `Preferisci MP4`, `Personalizzato`, `Solo analisi`);
- campo custom selector se preset `Personalizzato`;
- indicatore stato `yt-dlp`;
- indicatore stato `FFmpeg`;
- checkbox `Verifica audio finale` attiva di default.

### Output GUI

- area log testuale live;
- riepilogo formati trovati;
- stato finale con icona semantica;
- warning esplicito se l’app ha usato un fallback.

### Comportamenti UX obbligatori

- disabilitare il pulsante download se URL o cookie mancano;
- mostrare un warning preventivo se FFmpeg non è presente e il preset richiede merge; [cite:9]
- mostrare il selector finale realmente usato;
- distinguere tra errore di autenticazione e errore media. [cite:2][cite:9]

## Specifica di implementazione Python

### Dipendenze consigliate

- `yt-dlp` per probe e download. [cite:2][cite:24]
- `ffmpeg`/`ffprobe` come binari esterni. [cite:9]
- `argparse` o `typer` per CLI.
- `pathlib` per gestione path.
- `subprocess` per invocazione binari oppure API Python di `yt-dlp` dove appropriato.
- `json` e `logging` per audit.
- GUI opzionale: `tkinter`, `PySide6` o `customtkinter`.

### Moduli Python suggeriti

- `config.py`
- `validators.py`
- `cookies.py`
- `binaries.py`
- `formats.py`
- `planner.py`
- `downloader.py`
- `media_checks.py`
- `cli.py`
- `gui.py`
- `errors.py`

### Contratti minimi tra moduli

#### `probe_formats(url, cookies, ytdlp_path) -> FormatProbeResult`

Restituisce:
- lista formati;
- flag `has_video_only`;
- flag `has_audio_only`;
- flag `has_muxed_format`;
- eventuali errori di autenticazione o accesso. [cite:6][cite:18]

#### `plan_download(probe, preset, ffmpeg_available) -> DownloadPlan`

Restituisce:
- selector scelto;
- merge richiesto true/false;
- fallback chain;
- reason code della scelta.

#### `execute_download(plan, ctx) -> DownloadResult`

Restituisce:
- file path finale;
- selector effettivamente eseguito;
- merge effettuato true/false;
- stdout/stderr sanitizzati;
- exit code.

#### `validate_media_audio(file_path, ffprobe_path) -> AudioValidationResult`

Restituisce:
- `has_audio`; [cite:9][cite:12]
- codec audio;
- numero tracce audio;
- durata;
- eventuali errori tecnici.

## Pseudocodice di orchestrazione

```text
load_config()
validate_inputs()
resolve_binaries()
probe = probe_formats(url, cookies, ytdlp)
if probe.auth_failed: return FAILED_AUTH
plan = plan_download(probe, preset, ffmpeg_available)
for selector in plan.fallback_chain:
    result = execute_download(selector)
    if not result.success:
        continue
    validation = validate_media_audio(result.output)
    if validation.has_audio:
        return SUCCESS or SUCCESS_WITH_FALLBACK
return FAILED_AUDIO_VALIDATION or FAILED_MERGE
```

## Sicurezza e privacy

- I cookie sono credenziali sensibili e devono essere trattati come secret. [cite:2]
- L’app non deve mostrare il contenuto completo del cookie file nei log o nell’interfaccia.
- L’app non deve inviare cookie a servizi terzi diversi da SharePoint/Stream tramite `yt-dlp`.
- Eventuali crash dump devono mascherare path sensibili e nomi utente locali.
- Se viene implementata telemetria, deve essere opt-in e priva di dati di autenticazione.

## Test plan minimo

### Test funzionali

1. URL valido + cookie validi + FFmpeg presente + stream separati: output con audio. [cite:6][cite:9]
2. URL valido + cookie validi + FFmpeg assente + formato muxato disponibile: fallback a `best`. [cite:6][cite:9]
3. URL valido + cookie scaduti: `FAILED_AUTH`. [cite:2]
4. URL valido + formato richiesto non disponibile: fallback e successivo errore coerente. [cite:6]
5. Download riuscito ma file senza audio: `FAILED_AUDIO_VALIDATION`. [cite:9][cite:12]

### Test di regressione

- video breve e video lungo;
- output `.mp4` e output senza estensione predefinita;
- path Windows con spazi;
- `yt-dlp` nel PATH e fuori PATH; [cite:2]
- cookie file incompleto;
- URL con query string molto lunga. [cite:2]

## Criteri di accettazione

L’implementazione si considera conforme se:

- scarica correttamente video SharePoint autenticati tramite cookie Netscape; [cite:2]
- non usa preset video-only come default; [cite:6]
- verifica la disponibilità di FFmpeg quando necessario; [cite:9]
- rileva l’assenza di audio nel file finale prima di dichiarare successo; [cite:9][cite:12]
- produce messaggi di errore distinguendo autenticazione, formato, merge e validazione audio; [cite:2][cite:6][cite:9]
- supporta almeno una strategia di fallback automatica documentata. [cite:6]

## Decisioni implementative raccomandate

Per una prima release stabile, la combinazione più pragmatica è:

- CLI Python come canale principale;
- `yt-dlp` come motore di probe/download; [cite:24]
- `ffprobe` per verifica audio finale; [cite:9]
- preset di default `bestvideo+bestaudio/best`; [cite:6][cite:21]
- GUI leggera successiva, costruita sullo stesso orchestration layer.

Questa scelta minimizza i casi di falso successo e rende tracciabile l’intero problema “video scaricato senza audio”, che rappresenta il requisito più critico emerso nella pianificazione. [cite:6][cite:9]
