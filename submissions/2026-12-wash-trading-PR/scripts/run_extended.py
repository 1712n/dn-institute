"""Reproduce the post-review extension after running the initial investigation and peer checks."""
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
STEPS=['extended_profiles.py','extended_coordination.py','extended_bot_episodes.py',
       'extended_compensation.py','summarize_extended.py','render_extended.py',
       'verify_extended.py','build_trader_map.py','build_website.py']

if __name__=='__main__':
    for script in STEPS:
        print(f'Running {script}',flush=True)
        subprocess.run([sys.executable,str(ROOT/'scripts'/script)],cwd=ROOT,check=True)
