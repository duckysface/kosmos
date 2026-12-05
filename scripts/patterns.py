"""Motifs communs de Kosmos (consignes cachées, secrets, empreintes).

La source unique est `templates/agents/hooks/patterns.py` : elle est copiée à côté du hook mémoire de chaque
projet, qui doit rester autonome. Ce module la recharge pour les scripts de Kosmos (chargé par chemin :
`python -I` ne met pas le dossier du script dans sys.path).
"""
import importlib.util
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "templates" / "agents" / "hooks" / "patterns.py"

_flag, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # pas de __pycache__ dans templates/
try:
    _spec = importlib.util.spec_from_file_location("kosmos_patterns_source", SOURCE)
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
finally:
    sys.dont_write_bytecode = _flag
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
