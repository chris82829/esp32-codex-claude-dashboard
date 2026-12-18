#!/usr/bin/env python3
import os
from pathlib import Path
import sys
import certifi
os.environ.setdefault('SSL_CERT_FILE',certifi.where())
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
sys.path[:0]=[str(ROOT/'host'),str(ROOT/'gui')]
if '--bridge' in sys.argv:
    sys.argv.remove('--bridge')
    from dashboard import main
else:
    from app_gui import main
if __name__=='__main__':sys.exit(main())
