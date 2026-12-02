"""Utilidades compartidas por los módulos de la API."""
import hashlib
import os
import re
import unicodedata

from flask import jsonify, request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(BASE_DIR, "static", "uploads"))
ALLOWED_IMAGE_EXTS = {"png", "jpg", "jpeg", "webp"}
ALLOWED_DOC_EXTS = {"pdf"}
DEFAULT_CV = "/static/uploads/resumes/default_cv.pdf"


def body() -> dict:
    return request.get_json(silent=True) or {}


def field(name, default=None):
    """Lee un campo de JSON o de un formulario multipart."""
    data = body()
    if name in data:
        return data.get(name)
    return request.form.get(name, default)


def ok(status: int = 200, **payload):
    return jsonify({"ok": True, **payload}), status


def fail(message: str, status: int = 400):
    return jsonify({"ok": False, "error": message}), status


def actor() -> str:
    """Quién hace la petición (lo guardan los triggers de auditoría)."""
    return (request.headers.get("X-Actor") or "api").strip()[:60]


def slug_username(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9._-]+", ".", base.lower()).strip(".")
    return base[:50]


def parse_salario(valor):
    """'$7.500.000 COP' -> 7500000 ; 7500000 -> 7500000 ; '' -> None"""
    if valor is None or valor == "":
        return None
    if isinstance(valor, (int, float)):
        return valor
    digitos = re.sub(r"[^0-9]", "", str(valor))
    return int(digitos) if digitos else None


def avatar_url(semilla: str) -> str:
    """Avatar local con iniciales (no depende de servicios externos)."""
    return f"/avatar/{hashlib.md5((semilla or 'x').encode()).hexdigest()[:8]}.svg?n={_iniciales(semilla)}"


def _iniciales(nombre: str) -> str:
    partes = [p for p in re.split(r"\s+", (nombre or "").strip()) if p]
    return "".join(p[0] for p in partes[:2]).upper() or "?"


def ext_of(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if filename and "." in filename else ""
