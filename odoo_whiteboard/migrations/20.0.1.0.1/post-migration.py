from pathlib import Path
from runpy import run_path


def migrate(cr, version):
    if version:
        run_path(str(Path(__file__).resolve().parents[2] / 'models' / 'schema.py'))['verify_name_schema'](cr)
