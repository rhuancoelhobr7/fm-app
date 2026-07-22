"""Garante que `app` seja importável rodando pytest de qualquer diretório."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
