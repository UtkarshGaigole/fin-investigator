"""Run a project script with load_config() pointed at another config file: with_config.py CONFIG SCRIPT [args]."""
import runpy, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))  # repo root / src
import investigator.config as c
c.DEFAULT_CONFIG = c.Path(sys.argv[1])
script = sys.argv[2]
sys.argv = [script] + sys.argv[3:]
runpy.run_path(script, run_name="__main__")
