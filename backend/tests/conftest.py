import os
import sys

# Make `game` importable when pytest is run from the backend/ directory
# (or from anywhere else, since we insert an absolute path).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
