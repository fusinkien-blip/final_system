"""File handling: CSV exports, backups, logs, and the secret key file.

SQLite is the single source of truth for records. Files here are *outputs*
(exports, backups, logs), so there are no conflicting copies of the same data.
"""
import csv
import logging
import os
import secrets
import sqlite3
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from exceptions import FileProcessingError

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("CAMPUSBADGE_DATA", BASE_DIR / "data"))
EXPORT_DIR = DATA_DIR / "exports"
BACKUP_DIR = DATA_DIR / "backups"
UPLOAD_DIR = DATA_DIR / "uploads"
ERROR_LOG = DATA_DIR / "errors.log"
SECRET_FILE = DATA_DIR / "secret.key"
EXPORT_INDEX = EXPORT_DIR / "export_index.csv"

logger = logging.getLogger("campusbadge")


def ensure_dirs():
    try:
        for folder in (DATA_DIR, EXPORT_DIR, BACKUP_DIR, UPLOAD_DIR):
            folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.exception("Could not create data folders")
        raise FileProcessingError() from exc


def setup_logging():
    """Technical errors go to data/errors.log (append mode), never to the browser."""
    if logger.handlers:
        return
    logger.setLevel(logging.INFO)
    try:
        ensure_dirs()
        handler = RotatingFileHandler(ERROR_LOG, maxBytes=500_000, backupCount=2, encoding="utf-8")
    except (OSError, FileProcessingError):
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)


def load_or_create_secret_key():
    """Read the Flask secret key from a file, creating it on first run."""
    try:
        ensure_dirs()
        if SECRET_FILE.exists():
            key = SECRET_FILE.read_text(encoding="utf-8").strip()
            if len(key) >= 32:
                return key
            logger.warning("Secret key file was too short; creating a new one.")
        key = secrets.token_hex(32)
        SECRET_FILE.write_text(key, encoding="utf-8")
        return key
    except (OSError, FileProcessingError) as exc:
        logger.exception("Secret key file problem")
        raise FileProcessingError() from exc


def _safe_cell(value):
    """Stop spreadsheet formula injection (cells starting with = + - @)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def write_csv(prefix, headers, rows):
    """Validate and write a CSV report; returns the file path."""
    clean_rows = []
    for row in rows:
        row = list(row)
        if len(row) != len(headers):
            raise FileProcessingError("The report data was not in the expected format.")
        clean_rows.append([_safe_cell(cell) for cell in row])
    try:
        ensure_dirs()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = EXPORT_DIR / f"{prefix}_{stamp}.csv"
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(clean_rows)
        return path
    except OSError as exc:
        logger.exception("CSV write failed")
        raise FileProcessingError() from exc


def append_export_index(kind, filename, username):
    """Append one line to the export index (an audit trail of generated files)."""
    try:
        ensure_dirs()
        is_new = not EXPORT_INDEX.exists()
        with open(EXPORT_INDEX, "a", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            if is_new:
                writer.writerow(["created_at", "kind", "filename", "created_by"])
            writer.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), kind, filename, _safe_cell(username)])
    except (OSError, FileProcessingError):
        logger.exception("Could not append to export index")  # non-critical


def read_csv(path):
    """Read a CSV file back as a list of rows; handles missing/corrupted files."""
    try:
        with open(path, newline="", encoding="utf-8") as handle:
            return list(csv.reader(handle))
    except FileNotFoundError as exc:
        raise FileProcessingError("That file could not be found.") from exc
    except (OSError, csv.Error, UnicodeDecodeError) as exc:
        logger.exception("CSV read failed")
        raise FileProcessingError("That file appears to be damaged.") from exc


def list_files(folder, limit=15):
    """Newest files first; returns [] if the folder does not exist yet."""
    try:
        files = [p for p in Path(folder).iterdir() if p.is_file()]
    except OSError:
        return []
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "size_kb": max(1, p.stat().st_size // 1024),
             "modified": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")}
            for p in files[:limit]]


def tail_file(path, lines=20):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return [line.rstrip("\n") for line in handle.readlines()[-lines:]]
    except OSError:
        return []


def create_backup(db_path):
    """Copy the live SQLite database using SQLite's safe backup API."""
    try:
        ensure_dirs()
        target = BACKUP_DIR / f"campusbadge_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        source = sqlite3.connect(db_path)
        dest = sqlite3.connect(target)
        try:
            source.backup(dest)
        finally:
            dest.close()
            source.close()
        return target
    except (OSError, sqlite3.Error) as exc:
        logger.exception("Backup failed")
        raise FileProcessingError("The backup could not be created.") from exc


# ------------------------------------------------------------ uploaded images
IMAGE_SIGNATURES = {"png": b"\x89PNG\r\n\x1a\n", "jpg": b"\xff\xd8\xff", "gif": b"GIF8"}
MAX_IMAGE_BYTES = 1_000_000       # badge / organization images
MAX_LOGO_BYTES = 2_000_000        # site logo
IMAGE_MESSAGE = "Please upload a PNG, JPG, GIF or WEBP image."


def detect_image_type(data):
    """Check the real file contents (not the file name). SVG is not allowed on purpose."""
    for ext, signature in IMAGE_SIGNATURES.items():
        if data.startswith(signature):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def find_image(prefix):
    """Path of the saved image called <prefix>.<ext>, or None."""
    try:
        for path in UPLOAD_DIR.glob(f"{prefix}.*"):
            return path
    except OSError:
        pass
    return None


def remove_image(prefix):
    try:
        for path in UPLOAD_DIR.glob(f"{prefix}.*"):
            path.unlink()
    except OSError as exc:
        logger.exception("Could not remove image")
        raise FileProcessingError("The image could not be removed.") from exc


def save_image(prefix, data, max_bytes=MAX_IMAGE_BYTES):
    """Validate and save an uploaded image (PNG, JPG, GIF or WEBP) as <prefix>.<ext>."""
    if not data:
        raise FileProcessingError("Please choose an image file.")
    if len(data) > max_bytes:
        raise FileProcessingError(f"The image is too large. Please use a file under {max_bytes // 1_000_000} MB.")
    ext = detect_image_type(data)
    if ext is None:
        raise FileProcessingError(IMAGE_MESSAGE)
    try:
        ensure_dirs()
        remove_image(prefix)
        path = UPLOAD_DIR / f"{prefix}.{ext}"
        path.write_bytes(data)
        return path
    except OSError as exc:
        logger.exception("Image save failed")
        raise FileProcessingError("The image could not be saved.") from exc


def find_org_logo():
    return find_image("org-logo")


def remove_org_logo():
    remove_image("org-logo")


def save_org_logo(data):
    return save_image("org-logo", data, MAX_LOGO_BYTES)
