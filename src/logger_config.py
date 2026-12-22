import logging
from pathlib import Path


# Define project root directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Define logs directory
LOG_DIR = PROJECT_ROOT / "logs"

# Create logs directory if it doesn't exist
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Define log file path
LOG_FILE = LOG_DIR / "workflow.log"


def configure_logger():
    """
    Configure application logging to save logs into a file.
    """

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8")
        ],
        force=True
    )
