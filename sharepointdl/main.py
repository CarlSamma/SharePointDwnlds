"""Entry point principale per SharePoint Video Downloader."""
import sys
import argparse
from pathlib import Path

# Aggiungi la directory del package al path
sys.path.insert(0, str(Path(__file__).parent))

from gui import main as gui_main


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="SharePoint Video Downloader - CLI e GUI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Esempi:
  GUI (interfaccia grafica):
    python main.py gui
    python main.py

  CLI (riga di comando):
    python main.py download --sharepoint-url "https://..." --cookies cookies.txt --output ./video.mp4
    python main.py probe --sharepoint-url "https://..." --
    cokies cookies.txt
    python main.py check

Modalità:
  gui       Avvia l'interfaccia grafica (default)
  download  Scarica un video (CLI)
  probe     Mostra i formati disponibili (CLI)
  check     Verifica i binari di sistema (CLI)
        """
    )
    
    parser.add_argument(
        "mode",
        nargs="?",
        default="gui",
        choices=["gui", "cli", "download", "probe", "check"],
        help="Modalità di esecuzione (default: gui)"
    )
    
    args, remaining = parser.parse_known_args()
    
    if args.mode == "gui" or args.mode == "cli" and not remaining:
        # Avvia GUI
        gui_main()
    else:
        # Esegui CLI
        from cli import app
        sys.argv = [sys.argv[0]] + remaining
        app()


if __name__ == "__main__":
    main()
