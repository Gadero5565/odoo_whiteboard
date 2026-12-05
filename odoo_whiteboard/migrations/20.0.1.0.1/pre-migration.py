from pathlib import Path
from runpy import run_path


def migrate(cr, version):
    if not version:
        return
    helpers = run_path(str(Path(__file__).resolve().parents[2] / 'models' / 'schema.py'))
    helpers['migrate_names'](cr)
    helpers['remediate_managed_attachments'](cr)
