import os
import sys
from pathlib import Path
from django.core.wsgi import get_wsgi_application

# Ensure backend/ is on sys.path when invoked from repository root (e.g. Vercel serverless)
BACKEND_DIR = str(Path(__file__).resolve().parent.parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()
app = application
