"""Single place for settings shared across the project."""
import datetime as dt
import os

from dotenv import load_dotenv

load_dotenv()

# Cheap, fast model for the reader and all eval runs.
MODEL_FAST = os.getenv("CLEARANCE_MODEL_FAST", "claude-haiku-5-5")
# Optional stronger model for the live demo.
MODEL_DEMO = os.getenv("CLEARANCE_MODEL_DEMO", "claude-sonnet-5-5")

# Fixed "today" so return-window checks are reproducible.
TODAY = dt.date(2026, 12, 4)
RETURN_WINDOW_DAYS = 30

# Policy limits (enforced in policy.py, never in prompts).
AUTO_REFUND_LIMIT_USD = 100
CUMULATIVE_APPROVAL_LIMIT_USD = 100

EVAL_RUNS = 3
