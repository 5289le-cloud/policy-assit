"""Read simple local .env assignments without executing or expanding their values."""
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent


def load_local_env(path=None):
    if (os.environ.get('POLICY_ASSIST_LOAD_ENV') == '0'
            or os.environ.get('APP_ENV') == 'production' or os.environ.get('RENDER') == 'true'):
        return
    path = Path(path) if path is not None else ROOT / '.env'
    if not path.exists():
        return
    values = {}
    for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, separator, value = line.partition('=')
        key, value = key.strip(), value.strip()
        if not separator or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', key):
            raise ValueError(f'.env 第 {number} 行格式无效，请使用 NAME=value')
        if value.startswith(('"', "'")):
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError(f'.env 第 {number} 行引号不完整')
            value = value[1:-1]
        values[key] = value
    for key, value in values.items():
        os.environ.setdefault(key, value)
