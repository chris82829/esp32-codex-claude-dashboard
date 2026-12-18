"""Lightweight frozen background entry: never imports the GUI framework."""
import os
import sys
import certifi
os.environ.setdefault('SSL_CERT_FILE',certifi.where())
from dashboard import main
if __name__=='__main__':sys.exit(main())
