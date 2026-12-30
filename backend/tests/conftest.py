import sys
from pathlib import Path

# Lets the tests import engine.py, api.py and the rest.
sys.path.insert(0, str(Path(__file__).parents[1]))
