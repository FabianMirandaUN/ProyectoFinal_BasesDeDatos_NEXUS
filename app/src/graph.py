"""Motor NoSQL adicional: proyección del modelo relacional en Neo4j.

Arquitectura (persistencia políglota):
  * PostgreSQL es la FUENTE DE VERDAD: toda escritura va primero allí.
  * Neo4j es un MODELO DE LECTURA para consultas de grafo (camino más corto,
    grados de separación). Se reconstruye a partir de las vistas
    v_grafo_nodos y v_grafo_aristas después de cada escritura.
  * Si Neo4j no está disponible la app sigue funcionando: las mismas consultas
    se resuelven en PostgreSQL con la función fn_ruta_mas_corta (degradación
    elegante).
"""
import logging
import os
import threading
import time
from datetime import datetime

import db

log = logging.getLogger("nexus.graph")

NEO4J_URI = os.environ.get("NEO4J_URI", "")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "")

_driver = None
_lock = threading.Lock()
_sync_event = threading.Event()
_estado = {"disponible": False, "ultima_sync": None, "nodos": 0, "relaciones": 0, "error": None}


def _get_driver():
    global _driver
    if not NEO4J_URI:
        return None
    if _driver is None:
        from neo4j import GraphDatabase
        _driver = GraphDatabase.driver(
            NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD),
            connection_timeout=3, max_connection_lifetime=300,
        )
    return _driver


def sincronizar() -> bool:
    """Reconstruye el grafo de Neo4j a partir de las vistas de PostgreSQL."""
    drv = _get_driver()
    if drv is None:
        _estado.update(disponible=False, error="NEO4J_URI no configurado")
        return False
    with _lock:
        try:
            nodos = db.query("SELECT id, etiqueta, nombre, avatar FROM v_grafo_nodos")
            aristas = db.query("SELECT origen, destino, tipo, props FROM v_grafo_aristas")
            with drv.session() as s:
                s.run("MATCH (n:Nexus) DETACH DELETE n").consume()
                for etiqueta in {n["etiqueta"] for n in nodos}:
                    filas = [n for n in nodos if n["etiqueta"] == etiqueta]
                    # La etiqueta viene de una lista fija de la vista (no del usuario)
                    s.run(
                        f"UNWIND $filas AS f "
                        f"CREATE (n:Nexus:{etiqueta} {{id: f.id, nombre: f.nombre, avatar: f.avatar}})",
                        filas=filas,
                    ).consume()
                s.run("CREATE INDEX nexus_id IF NOT EXISTS FOR (n:Nexus) ON (n.id)").consume()
                for tipo in {a["tipo"] for a in aristas}:
                    filas = [{"o": a["origen"], "d": a["destino"], "p": a["props"] or {}}
                             for a in aristas if a["tipo"] == tipo]
                    s.run(
                        f"UNWIND $filas AS f "
                        f"MATCH (a:Nexus {{id: f.o}}), (b:Nexus {{id: f.d}}) "
                        f"CREATE (a)-[r:{tipo}]->(b) SET r += f.p",
                        filas=filas,
                    ).consume()
            _estado.update(disponible=True, ultima_sync=datetime.now().isoformat(timespec="seconds"),
                           nodos=len(nodos), relaciones=len(aristas), error=None)
            return True
        except Exception as exc:  # Neo4j apagado, credenciales malas, etc.
            _estado.update(disponible=False, error=str(exc)[:200])
            log.warning("Neo4j no disponible, se usará PostgreSQL: %s", exc)
            return False


def solicitar_sincronizacion() -> None:
    """Pide una sincronización en segundo plano (se agrupan las ráfagas)."""
    _sync_event.set()


def _worker():
    while True:
        _sync_event.wait()
        time.sleep(0.8)  # agrupa varias escrituras seguidas en una sola sincronización
        _sync_event.clear()
        sincronizar()


def iniciar() -> None:
    if not NEO4J_URI:
        log.info("Neo4j deshabilitado: las consultas de grafo usarán PostgreSQL.")
        return
    threading.Thread(target=_worker, daemon=True, name="neo4j-sync").start()
    solicitar_sincronizacion()


def estado() -> dict:
    return dict(_estado, configurado=bool(NEO4J_URI))


# ---------------------------------------------------------------------------
# Consultas de grafo con respaldo en PostgreSQL
# ---------------------------------------------------------------------------
def _ruta_postgres(origen: str, destino: str, max_saltos: int, solo_conexiones: bool):
    filas = db.query(
        "SELECT r.paso, r.nodo_id, r.rel_tipo, r.rel_desde, r.rel_hasta, n.etiqueta, n.nombre, n.avatar "
        "FROM fn_ruta_mas_corta(%s, %s, %s, %s) r "
        "LEFT JOIN v_grafo_nodos n ON n.id = r.nodo_id ORDER BY r.paso",
        [origen, destino, max_saltos, solo_conexiones],
    )
    if not filas:
        return None
    nodos = [{"id": f["nodo_id"], "label": f["nombre"], "nombre": f["nombre"],
              "tipo": f["etiqueta"], "avatar": f["avatar"]} for f in filas]
    rels = [{"from": f["rel_desde"], "to": f["rel_hasta"], "tipo": f["rel_tipo"]}
            for f in filas if f["rel_tipo"]]
    return nodos, rels


def _ruta_neo4j(origen: str, destino: str, max_saltos: int, solo_conexiones: bool):
    drv = _get_driver()
    if drv is None or not _estado["disponible"]:
        raise RuntimeError("Neo4j no disponible")
    patron = f"[:CONECTA_CON*1..{int(max_saltos)}]" if solo_conexiones else f"[*..{int(max_saltos)}]"
    q = (
        "MATCH (a:Nexus {id: $o}), (b:Nexus {id: $d}) "
        f"MATCH p = shortestPath((a)-{patron}-(b)) "
        "RETURN [n IN nodes(p) | {id: n.id, nombre: n.nombre, avatar: n.avatar, "
        "        tipo: [l IN labels(n) WHERE l <> 'Nexus'][0]}] AS nodos, "
        "       [r IN relationships(p) | {from: startNode(r).id, to: endNode(r).id, tipo: type(r)}] AS rels"
    )
    with drv.session() as s:
        rec = s.run(q, o=origen, d=destino).single()
    if not rec:
        return None
    nodos = [dict(n, label=n["nombre"]) for n in rec["nodos"]]
    return nodos, list(rec["rels"])


def ruta_mas_corta(origen: str, destino: str, max_saltos: int = 8, solo_conexiones: bool = False):
    """Devuelve (nodos, relaciones, motor) o (None, None, motor)."""
    try:
        res = _ruta_neo4j(origen, destino, max_saltos, solo_conexiones)
        motor = "neo4j"
    except Exception:
        res = None
        motor = "postgresql"
    if res is None:  # Neo4j caído o aún sin sincronizar: responde PostgreSQL
        res = _ruta_postgres(origen, destino, max_saltos, solo_conexiones)
        motor = "postgresql"
    if not res:
        return None, None, motor
    return res[0], res[1], motor
