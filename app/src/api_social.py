"""Red social: publicaciones, comentarios, reacciones, mensajes, conexiones y búsqueda."""
import json
import os
import uuid

from flask import Blueprint, jsonify, request

import db
from common import ALLOWED_IMAGE_EXTS, UPLOAD_FOLDER, actor, body, ext_of, fail, field, ok

bp = Blueprint("social", __name__)

NOMBRE_CUENTA = """
    coalesce(us.nombre, em.nombre, c.username)              AS otro_nombre,
    coalesce(us.avatar_url, em.logo_url, '')                AS otro_avatar,
    coalesce(us.rol_profesional, em.sector, 'Administración') AS otro_rol
"""


# ---------------------------------------------------------------------------
# Publicaciones
# ---------------------------------------------------------------------------
@bp.route("/api/posts", methods=["GET", "POST"])
def posts():
    if request.method == "GET":
        user_id = request.args.get("user_id")
        page = max(1, request.args.get("page", 1, type=int))
        limit = max(1, min(50, request.args.get("limit", 6, type=int)))
        total = db.query_one("SELECT count(*)::int AS n FROM publicacion")["n"]
        filas = db.query("""
            SELECT p.id, p.contenido, p.imagen_url, to_char(p.fecha, 'YYYY-MM-DD HH24:MI') AS fecha,
                   u.id AS autor_id, u.nombre AS autor_nombre, u.avatar_url AS autor_avatar, u.rol_profesional AS autor_rol,
                   coalesce((SELECT json_agg(json_build_object('id', h.id, 'nombre', h.nombre))
                               FROM publicacion_habilidad ph JOIN habilidad h ON h.id = ph.habilidad_id
                              WHERE ph.publicacion_id = p.id), '[]') AS habilidades,
                   (SELECT count(*) FROM reaccion r WHERE r.publicacion_id = p.id)::int AS total_likes,
                   coalesce((SELECT array_agg(r.usuario_id) FROM reaccion r WHERE r.publicacion_id = p.id), '{}') AS likers_ids,
                   coalesce((SELECT json_agg(json_build_object('id', c.id, 'autor_id', a.id, 'autor_nombre', a.nombre,
                                     'autor_avatar', a.avatar_url, 'contenido', c.contenido,
                                     'fecha', to_char(c.fecha, 'YYYY-MM-DD HH24:MI')) ORDER BY c.fecha)
                               FROM comentario c JOIN usuario a ON a.id = c.autor_id
                              WHERE c.publicacion_id = p.id), '[]') AS comentarios
              FROM publicacion p JOIN usuario u ON u.id = p.autor_id
             ORDER BY p.fecha DESC, p.id DESC
             LIMIT %s OFFSET %s""", [limit, (page - 1) * limit])
        for p in filas:
            p["liked_by_me"] = bool(user_id) and user_id in p["likers_ids"]
            p["total_comentarios"] = len(p["comentarios"])
        return jsonify({"posts": filas, "total_posts": total, "page": page,
                        "has_more": (page - 1) * limit + len(filas) < total})

    uid = field("usuario_id")
    contenido = (field("contenido") or "").strip()
    if not uid or not contenido:
        return fail("usuario_id y contenido son requeridos.")
    habs = field("habilidades_ids") or []
    if isinstance(habs, str):
        try:
            habs = json.loads(habs)
        except ValueError:
            habs = [h.strip() for h in habs.split(",") if h.strip()]

    imagen_url = field("imagen_url") or ""
    archivo = request.files.get("imagen")
    if archivo and archivo.filename and ext_of(archivo.filename) in ALLOWED_IMAGE_EXTS:
        nombre = f"post_{uid}_{uuid.uuid4().hex[:6]}.{ext_of(archivo.filename)}"
        archivo.save(os.path.join(UPLOAD_FOLDER, "posts", nombre))
        imagen_url = f"/static/uploads/posts/{nombre}"

    with db.tx(actor()) as conn:
        pid = conn.execute("INSERT INTO publicacion (autor_id, contenido, imagen_url) VALUES (%s, %s, %s) RETURNING id",
                           [uid, contenido, imagen_url]).fetchone()["id"]
        if habs:
            conn.execute("INSERT INTO publicacion_habilidad (publicacion_id, habilidad_id) "
                         "SELECT %s, unnest(%s::varchar[]) ON CONFLICT DO NOTHING", [pid, habs])
    return ok(201, id=pid)


@bp.post("/api/posts/<pid>/comentarios")
def comentar(pid):
    data = body()
    uid, contenido = data.get("usuario_id"), (data.get("contenido") or "").strip()
    if not uid or not contenido:
        return fail("usuario_id y contenido son requeridos.")
    fila = db.execute(
        "WITH c AS (INSERT INTO comentario (publicacion_id, autor_id, contenido) VALUES (%s, %s, %s) "
        "           RETURNING id, autor_id, contenido, fecha) "
        "SELECT c.id, c.autor_id, u.nombre AS autor_nombre, u.avatar_url AS autor_avatar, c.contenido, "
        "       to_char(c.fecha, 'YYYY-MM-DD HH24:MI') AS fecha FROM c JOIN usuario u ON u.id = c.autor_id",
        [pid, uid, contenido], actor=uid)
    return ok(201, comentario=fila[0])


@bp.post("/api/posts/<pid>/like")
def like(pid):
    uid = body().get("usuario_id")
    if not uid:
        return fail("usuario_id es requerido.")
    with db.tx(uid) as conn:
        borrado = conn.execute("DELETE FROM reaccion WHERE usuario_id = %s AND publicacion_id = %s RETURNING 1",
                               [uid, pid]).fetchone()
        if not borrado:
            conn.execute("INSERT INTO reaccion (usuario_id, publicacion_id) VALUES (%s, %s)", [uid, pid])
        total = conn.execute("SELECT count(*)::int AS n FROM reaccion WHERE publicacion_id = %s", [pid]).fetchone()["n"]
    return ok(liked=not borrado, total_likes=total)


# ---------------------------------------------------------------------------
# Mensajes directos (el trigger trg_mensaje_tipo decide si es directo o solicitud)
# ---------------------------------------------------------------------------
@bp.get("/api/mensajes/conversaciones")
def conversaciones():
    uid = request.args.get("user_id")
    if not uid:
        return jsonify({"conversaciones": []})
    filas = db.query(f"""
        WITH m AS (
            SELECT CASE WHEN de_id = %(u)s THEN para_id ELSE de_id END AS otro, id, contenido, fecha, tipo
              FROM mensaje WHERE %(u)s IN (de_id, para_id)),
        ult AS (SELECT DISTINCT ON (otro) * FROM m ORDER BY otro, fecha DESC, id DESC)
        SELECT ult.otro AS otro_id, {NOMBRE_CUENTA},
               EXISTS (SELECT 1 FROM conexion x WHERE (x.cuenta_a, x.cuenta_b) =
                       (LEAST(ult.otro, %(u)s), GREATEST(ult.otro, %(u)s))) AS conectados,
               ult.contenido AS ultimo_contenido, to_char(ult.fecha, 'YYYY-MM-DD HH24:MI') AS ultimo_fecha,
               ult.tipo AS ultimo_tipo,
               (SELECT count(*) FROM mensaje x WHERE x.de_id = ult.otro AND x.para_id = %(u)s AND NOT x.leido)::int AS no_leidos
          FROM ult JOIN cuenta c ON c.id = ult.otro
          LEFT JOIN usuario us ON us.id = c.id LEFT JOIN empresa em ON em.id = c.id
         ORDER BY ult.fecha DESC""", {"u": uid})
    for f in filas:
        f["bandeja"] = "principal" if f["conectados"] or f["ultimo_tipo"] == "directo" else "solicitud"
    return jsonify({"conversaciones": filas})


@bp.get("/api/mensajes/chat/<otro_id>")
def chat(otro_id):
    uid = request.args.get("user_id")
    if not uid:
        return fail("Falta user_id.")
    with db.tx(uid) as conn:
        conn.execute("UPDATE mensaje SET leido = true WHERE de_id = %s AND para_id = %s AND NOT leido", [otro_id, uid])
        info = conn.execute(f"""
            SELECT c.id AS otro_id, {NOMBRE_CUENTA},
                   EXISTS (SELECT 1 FROM conexion x WHERE (x.cuenta_a, x.cuenta_b) =
                           (LEAST(c.id, %(u)s), GREATEST(c.id, %(u)s))) AS conectados
              FROM cuenta c LEFT JOIN usuario us ON us.id = c.id LEFT JOIN empresa em ON em.id = c.id
             WHERE c.id = %(o)s""", {"u": uid, "o": otro_id}).fetchone()
        if not info:
            return fail("Contacto no encontrado.", 404)
        info["mensajes"] = conn.execute("""
            SELECT id, contenido, to_char(fecha, 'YYYY-MM-DD HH24:MI') AS fecha, tipo, leido, (de_id = %(u)s) AS de_mi
              FROM mensaje
             WHERE (de_id = %(u)s AND para_id = %(o)s) OR (de_id = %(o)s AND para_id = %(u)s)
             ORDER BY fecha, id""", {"u": uid, "o": otro_id}).fetchall()
    return jsonify(info)


@bp.post("/api/mensajes/enviar")
def enviar_mensaje():
    data = body()
    de, para, contenido = data.get("de_id"), data.get("para_id"), (data.get("contenido") or "").strip()
    if not de or not para or not contenido:
        return fail("Datos de mensaje incompletos.")
    fila = db.execute(
        "INSERT INTO mensaje (de_id, para_id, contenido) VALUES (%s, %s, %s) "
        "RETURNING id, tipo, to_char(fecha, 'YYYY-MM-DD HH24:MI') AS fecha", [de, para, contenido], actor=de)[0]
    return ok(201, **fila)


@bp.post("/api/mensajes/aceptar-solicitud/<otro_id>")
def aceptar_solicitud_mensaje(otro_id):
    uid = body().get("user_id")
    if not uid:
        return fail("user_id es requerido.")
    db.call("CALL sp_aceptar_conexion(%s, %s)", [uid, otro_id], actor=uid)
    return ok(mensaje="Solicitud aceptada y conexión profesional establecida.")


# ---------------------------------------------------------------------------
# Solicitudes de conexión
# ---------------------------------------------------------------------------
@bp.post("/api/conexiones/solicitar")
@bp.post("/api/conectar")
def solicitar_conexion():
    data = body()
    de = data.get("de_id") or data.get("u1")
    para = data.get("para_id") or data.get("u2")
    if not de or not para:
        return fail("Parámetros de_id y para_id requeridos.")
    if de == para:
        return fail("No puedes enviarte una solicitud a ti mismo.")
    if db.query_one("SELECT 1 FROM conexion WHERE (cuenta_a, cuenta_b) = (LEAST(%s, %s), GREATEST(%s, %s))",
                    [de, para, de, para]):
        return fail("Ya estás conectado con este profesional.")
    if db.query_one("SELECT 1 FROM solicitud_conexion WHERE estado = 'pendiente' "
                    "AND LEAST(de_id, para_id) = LEAST(%s, %s) AND GREATEST(de_id, para_id) = GREATEST(%s, %s)",
                    [de, para, de, para]):
        return fail("Ya existe una solicitud de conexión pendiente entre ambos.")
    db.execute("INSERT INTO solicitud_conexion (de_id, para_id) VALUES (%s, %s)", [de, para], actor=de)
    return ok(201, mensaje="Solicitud de conexión enviada con éxito.")


@bp.get("/api/conexiones/solicitudes")
def solicitudes():
    uid = request.args.get("user_id")
    if not uid:
        return fail("user_id es requerido.")
    sql = """
        SELECT u.id, u.nombre, u.avatar_url AS avatar, u.rol_profesional AS rol,
               ci.nombre || ', ' || ci.pais AS ubicacion,
               coalesce((SELECT array_agg(h.nombre ORDER BY uh.nivel DESC) FROM usuario_habilidad uh
                           JOIN habilidad h ON h.id = uh.habilidad_id WHERE uh.usuario_id = u.id), '{{}}') AS habilidades,
               to_char(s.fecha, 'YYYY-MM-DD HH24:MI') AS fecha
          FROM solicitud_conexion s JOIN usuario u ON u.id = s.{otro}
          LEFT JOIN ciudad ci ON ci.id = u.ciudad_id
         WHERE s.{yo} = %s AND s.estado = 'pendiente' ORDER BY s.fecha DESC"""
    return jsonify({"ok": True,
                    "recibidas": db.query(sql.format(otro="de_id", yo="para_id"), [uid]),
                    "enviadas": db.query(sql.format(otro="para_id", yo="de_id"), [uid])})


@bp.post("/api/conexiones/aceptar")
def aceptar_conexion():
    data = body()
    uid, sol = data.get("user_id"), data.get("solicitante_id")
    if not uid or not sol:
        return fail("user_id y solicitante_id son requeridos.")
    db.call("CALL sp_aceptar_conexion(%s, %s)", [uid, sol], actor=uid)
    return ok(mensaje="¡Solicitud aceptada y conexión profesional establecida!")


@bp.post("/api/conexiones/rechazar")
def rechazar_conexion():
    data = body()
    uid, otro = data.get("user_id"), data.get("otro_id")
    if not uid or not otro:
        return fail("user_id y otro_id son requeridos.")
    db.execute("UPDATE solicitud_conexion SET estado = 'rechazada' WHERE estado = 'pendiente' "
               "AND LEAST(de_id, para_id) = LEAST(%s, %s) AND GREATEST(de_id, para_id) = GREATEST(%s, %s)",
               [uid, otro, uid, otro], actor=uid)
    return ok(mensaje="Solicitud cancelada / eliminada con éxito.")


# ---------------------------------------------------------------------------
# Buscador global (sin tildes ni mayúsculas gracias a fn_normalizar)
# ---------------------------------------------------------------------------
@bp.get("/api/search")
def buscar():
    q = (request.args.get("q") or "").strip()
    vacio = {"usuarios": [], "empresas": [], "vacantes": [], "proyectos": [], "habilidades": []}
    if not q:
        return jsonify(vacio)
    p = {"q": q}
    like = "LIKE '%%' || fn_normalizar(%(q)s) || '%%'"
    return jsonify({
        "usuarios": db.query(f"""
            SELECT u.id, u.nombre, u.avatar_url AS avatar, u.rol_profesional AS rol,
                   ci.nombre || ', ' || ci.pais AS ubicacion
              FROM usuario u LEFT JOIN ciudad ci ON ci.id = u.ciudad_id
             WHERE fn_normalizar(u.nombre || ' ' || u.rol_profesional || ' ' || coalesce(ci.nombre, '')) {like}
             ORDER BY u.nombre LIMIT 5""", p),
        "empresas": db.query(f"""
            SELECT e.id, e.nombre, coalesce(e.logo_url, '') AS logo, e.sector, ci.nombre AS ubicacion
              FROM empresa e LEFT JOIN ciudad ci ON ci.id = e.ciudad_id
             WHERE fn_normalizar(e.nombre || ' ' || e.sector || ' ' || coalesce(ci.nombre, '')) {like}
             ORDER BY e.nombre LIMIT 5""", p),
        "vacantes": db.query(f"""
            SELECT o.id, o.titulo, o.empresa_nombre AS empresa, o.salario_texto AS salario, o.modalidad
              FROM v_ofertas_detalle o
             WHERE fn_normalizar(o.titulo || ' ' || coalesce(o.descripcion, '') || ' ' || o.empresa_nombre) {like}
             ORDER BY o.activa DESC, o.titulo LIMIT 5""", p),
        "proyectos": db.query(f"""
            SELECT p.id, p.titulo, p.categoria AS area FROM proyecto p
             WHERE fn_normalizar(p.titulo || ' ' || coalesce(p.descripcion, '')) {like}
             ORDER BY p.titulo LIMIT 5""", p),
        "habilidades": db.query(f"""
            SELECT h.id, h.nombre, h.categoria FROM habilidad h
             WHERE fn_normalizar(h.nombre || ' ' || h.categoria) {like} ORDER BY h.nombre LIMIT 5""", p),
    })
