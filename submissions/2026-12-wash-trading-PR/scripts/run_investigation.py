"""Run the full local investigation, evidence verification and offline map generation."""
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
STEPS=['investigate.py','investigate_groups.py','investigate_events.py','investigate_robustness.py',
       'summarize_investigation.py','render_investigation.py','verify_investigation.py','build_trader_map.py']


def main():
    started=time.perf_counter()
    for script in STEPS:
        print(f'\nRunning {script}',flush=True)
        subprocess.run([sys.executable,str(ROOT/'scripts'/script)],cwd=ROOT,check=True)
    print(f'Investigation complete in {time.perf_counter()-started:.1f} seconds',flush=True)


if __name__=='__main__':
    main()
