"""WSGI entry point for PythonAnywhere; keep data and keys out of the upload."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ['APP_ENV'] = 'production'
os.environ.setdefault('POLICY_ASSIST_DB', str(ROOT / 'data' / 'policy.db'))
os.environ.setdefault('ALLOWED_HOSTS', Path.home().name + '.pythonanywhere.com')

from server import create_app, load_secret

# Create once with owner-only permissions; reuse on every web app reload.
if not os.environ.get('SECRET_KEY'):
    os.environ['SECRET_KEY'] = load_secret(production=False)

application = create_app()
