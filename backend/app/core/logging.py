"""Logging that never records API keys. Student text is not logged."""
import logging
import re
from logging.handlers import RotatingFileHandler

from app.core.config import ROOT_DIR

_SECRET = re.compile(r"(AIza[0-9A-Za-z_\-]{20,}|gsk_[0-9A-Za-z]{20,}|sk-or-[0-9A-Za-z\-]{20,}|Bearer\s+\S+)")


class RedactSecrets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if _SECRET.search(message):
            record.msg, record.args = _SECRET.sub("[redacted]", message), ()
        return True


def configure_logging(level: str = "INFO") -> None:
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:  # a log file survives the console window being closed
        (ROOT_DIR / "logs").mkdir(exist_ok=True)
        handlers.append(RotatingFileHandler(ROOT_DIR / "logs" / "paperwise.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"))
    except OSError:
        pass
    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(RedactSecrets())
    root = logging.getLogger()
    root.handlers[:] = handlers
    root.setLevel(level.upper())
    # httpx logs full URLs at INFO; keep it quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
