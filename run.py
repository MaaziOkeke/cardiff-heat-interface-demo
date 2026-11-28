"""One-command setup, test, and demo runner (Python 3.11+)."""
import subprocess
import sys
import venv
from pathlib import Path

root = Path(__file__).resolve().parent
python = root / '.venv' / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
if not python.exists():
    venv.create(root / '.venv', with_pip=True)
subprocess.run([str(python), '-m', 'pip', 'install', '-r', str(root / 'requirements.txt')], check=True)
subprocess.run([str(python), '-m', 'pytest', '-q'], cwd=root, check=True)
subprocess.run([str(python), str(root / 'demo.py')], cwd=root, check=True)
