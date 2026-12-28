import json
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


class JSONFormatter(logging.Formatter):
    """
    Convert logging records into structured JSON.
    """

    def format(self, record):

        log_data = {
            "timestamp": self.formatTime(
                record,
                "%Y-%m-%d %H:%M:%S"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage()
        }

        optional_fields = [
            "event_id",
            "attempt_number",
            "status_code",
            "retry_reason",
            "retry_delay",
            "final_status"
        ]

        for field in optional_fields:
            if hasattr(record, field):
                log_data[field] = getattr(record, field)

        if record.exc_info:
            log_data["exception"] = self.formatException(
                record.exc_info
            )

        return json.dumps(log_data, ensure_ascii=False)


def configure_logger():
    """
    Configure application logging using JSON formatting.
    """

    file_handler = logging.FileHandler(
        LOG_FILE,
        encoding="utf-8"
    )

    file_handler.setFormatter(JSONFormatter())

    logging.basicConfig(
        level=logging.INFO,
        handlers=[file_handler],
        force=True
    )
