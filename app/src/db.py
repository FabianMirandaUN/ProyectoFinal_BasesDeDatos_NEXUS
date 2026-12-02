"""Acceso a PostgreSQL: pool de conexiones, transacciones y traducción de errores.

La API nunca arma SQL concatenando texto del usuario: todo va con parámetros
(%s), lo que evita inyección SQL. La lógica de negocio pesada vive en la base
de datos (funciones, procedimientos, vistas y triggers); aquí solo se llama.
"""
import os
import time
from contextlib import contextmanager

import psycopg
from psycopg import errors
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def _conninfo() -> str:
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("DB_HOST", "db"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ.get("DB_NAME", "nexus"),
        user=os.environ.get("DB_USER", "nexus"),
        password=os.environ.get("DB_PASSWORD", ""),
        application_name="nexus-api",
    )


pool = ConnectionPool(
    conninfo=_conninfo(),
    min_size=1,
    max_size=int(os.environ.get("DB_POOL_SIZE", "10")),
    kwargs={"row_factory": dict_row},
    open=False,
)


def open_pool(retries: int = 30, wait: float = 2.0) -> None:
    """Abre el pool esperando a que PostgreSQL acepte conexiones."""
    last = None
    for _ in range(retries):
        try:
            pool.open(wait=True, timeout=5)
            with pool.connection() as conn:
                conn.execute("SELECT 1")
            return
        except Exception as exc:  # la BD todavía está arrancando
            last = exc
            time.sleep(wait)
    raise RuntimeError(f"No fue posible conectar con PostgreSQL: {last}")


@contextmanager
def tx(actor: str | None = None):
    """Abre una transacción. Todo lo que se ejecute dentro se confirma junto
    (COMMIT) o se revierte junto (ROLLBACK) si ocurre una excepción.

    `actor` queda disponible para los triggers de auditoría vía
    current_setting('app.actor').
    """
    with pool.connection() as conn:
        with conn.transaction():
            if actor:
                conn.execute("SELECT set_config('app.actor', %s, true)", [str(actor)])
            yield conn


def query(sql: str, params=None) -> list[dict]:
    with pool.connection() as conn:
        return conn.execute(sql, params or []).fetchall()


def query_one(sql: str, params=None) -> dict | None:
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params=None, actor: str | None = None) -> list[dict]:
    with tx(actor) as conn:
        cur = conn.execute(sql, params or [])
        return cur.fetchall() if cur.description else []


def call(procedure_sql: str, params=None, actor: str | None = None) -> dict:
    """Ejecuta CALL sp_x(...) y devuelve los parámetros INOUT como dict."""
    with tx(actor) as conn:
        cur = conn.execute(procedure_sql, params or [])
        return (cur.fetchone() or {}) if cur.description else {}


def describe_error(exc: psycopg.Error) -> tuple[int, str]:
    """Convierte un error de PostgreSQL en (código HTTP, mensaje para el usuario)."""
    diag = getattr(exc, "diag", None)
    msg = (diag.message_primary if diag and diag.message_primary else str(exc)).strip()

    if isinstance(exc, errors.RaiseException):          # RAISE EXCEPTION de nuestra lógica
        return 400, msg
    if isinstance(exc, errors.UniqueViolation):
        return 409, "Ya existe un registro con esos datos (valor duplicado)."
    if isinstance(exc, errors.ForeignKeyViolation):
        return 400, "Alguno de los registros relacionados no existe."
    if isinstance(exc, errors.CheckViolation):
        return 400, f"Dato no válido: no cumple la restricción {diag.constraint_name if diag else ''}."
    if isinstance(exc, errors.NotNullViolation):
        return 400, f"Falta un dato obligatorio ({diag.column_name if diag else ''})."
    if isinstance(exc, (errors.InvalidTextRepresentation, errors.NumericValueOutOfRange)):
        return 400, "Formato de dato no válido."
    if isinstance(exc, psycopg.OperationalError):
        return 503, "La base de datos no está disponible en este momento."
    return 500, "Error interno de base de datos."
