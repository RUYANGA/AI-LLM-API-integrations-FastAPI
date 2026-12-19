"""Extract plain text from uploaded documents."""

import csv
import io
from collections.abc import Callable
from pathlib import Path

import docx
import openpyxl
import pptx
from pypdf import PdfReader

IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


class UnsupportedFileError(ValueError):
    pass


class EmptyDocumentError(ValueError):
    pass
