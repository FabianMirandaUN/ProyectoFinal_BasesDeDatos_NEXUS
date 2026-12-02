"""NexusPro · API REST (Flask) sobre PostgreSQL con Neo4j como motor adicional.

Punto de entrada. Registra los módulos de la API, el manejo de errores y las
rutas de estado general. En Docker se ejecuta con gunicorn (ver Dockerfile).
"""
import hashlib
import logging
import os

import psycopg
from flask import Flask, Response, jsonify, render_template, request, send_from_directory

import db
import graph
from common import UPLOAD_FOLDER, fail, ok, actor

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("nexus")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # subidas de hasta 8 MB
app.json.ensure_ascii = False
app.json.sort_keys = False

for sub in ("avatars", "portfolio", "resumes", "posts"):
    os.makedirs(os.path.join(UPLOAD_FOLDER, sub), exist_ok=True)

from api_cuentas import bp as cuentas_bp      # noqa: E402
from api_red import bp as red_bp              # noqa: E402
from api_social import bp as social_bp        # noqa: E402

app.register_blueprint(cuentas_bp)
app.register_blueprint(red_bp)
app.register_blueprint(social_bp)


# ---------------------------------------------------------------------------
# Manejo de errores: cualquier error de PostgreSQL se devuelve como JSON claro
# ---------------------------------------------------------------------------
@app.errorhandler(psycopg.Error)
def handle_db_error(exc):
    status, message = db.describe_error(exc)
    if status >= 500:
        log.exception("Error de base de datos")
    return jsonify({"ok": False, "error": message}), status


@app.errorhandler(404)
def handle_404(_):
    if request.path.startswith("/api/"):
        return fail("Recurso no encontrado.", 404)
    return "No encontrado", 404


@app.errorhandler(405)
def handle_405(_):
    return fail("Método HTTP no permitido para esta ruta.", 405)


@app.after_request
def after(resp):
    # Toda escritura exitosa en PostgreSQL se refleja después en Neo4j
    if (request.path.startswith("/api/") and request.method in ("POST", "PUT", "DELETE")
            and resp.status_code < 400):
        graph.solicitar_sincronizacion()
    return resp


# ---------------------------------------------------------------------------
# Interfaz web, archivos y documentación
# ---------------------------------------------------------------------------
@app.get("/")
def index():
    return render_template("index.html")


@app.get("/favicon.ico")
def favicon():
    return send_from_directory(os.path.join(app.static_folder, "img"), "favicon.png")


@app.get("/docs")
def docs():
    return send_from_directory(os.path.join(app.static_folder, "docs"), "index.html")


@app.get("/static/uploads/<path:filename>")
def serve_upload(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.get("/avatar/<code>.svg")
def avatar_svg(code):
    """Avatar SVG con iniciales generado localmente (reemplaza servicios externos)."""
    letras = "".join(ch for ch in (request.args.get("n") or "?") if ch.isalnum())[:2].upper() or "?"
    paleta = ["#8EBAFF", "#FDE68A", "#A7F3D0", "#FBCFE8", "#C7D2FE", "#FED7AA", "#99F6E4"]
    color = paleta[int(hashlib.md5(code.encode()).hexdigest(), 16) % len(paleta)]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
           f'<rect width="100" height="100" fill="{color}"/>'
           f'<text x="50" y="50" dy=".35em" text-anchor="middle" font-family="Arial, sans-serif" '
           f'font-size="40" font-weight="700" fill="#050507">{letras}</text></svg>')
    return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------------------
# Salud, estado global y administración
# ---------------------------------------------------------------------------
@app.get("/api/salud")
def salud():
    pg = db.query_one("SELECT version() AS version, current_database() AS bd, now() AS hora")
    return jsonify({"api": "ok", "postgresql": pg["version"].split(" on ")[0].split(" (")[0],
                    "base_de_datos": pg["bd"], "neo4j": graph.estado()})


@app.post("/api/seed")
def api_seed():
    db.call("CALL sp_restaurar_datos_demo()", actor=actor())
    return ok(mensaje="Base de datos restaurada con los datos iniciales del proyecto.")


@app.get("/api/auditoria")
def api_auditoria():
    limite = max(1, min(200, request.args.get("limit", 25, type=int)))
    tabla = request.args.get("tabla")
    filas = db.query(
        "SELECT id, tabla, operacion, registro, actor, "
        "       to_char(fecha AT TIME ZONE 'America/Bogota', 'YYYY-MM-DD HH24:MI:SS') AS fecha, "
        "       datos_antes, datos_despues "
        "  FROM auditoria WHERE (%s::text IS NULL OR tabla = %s) ORDER BY id DESC LIMIT %s",
        [tabla, tabla, limite],
    )
    return jsonify({"registros": filas})


@app.get("/api/bd/objetos")
def api_objetos_bd():
    """Inventario de la lógica programada dentro de PostgreSQL (para la demo)."""
    rutinas = db.query(
        "SELECT p.proname AS nombre, CASE p.prokind WHEN 'p' THEN 'procedimiento' ELSE 'funcion' END AS tipo, "
        "       pg_get_function_identity_arguments(p.oid) AS argumentos, l.lanname AS lenguaje "
        "  FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace JOIN pg_language l ON l.oid = p.prolang "
        " WHERE n.nspname = 'public' AND (p.proname LIKE 'fn\\_%%' OR p.proname LIKE 'sp\\_%%') "
        " ORDER BY tipo, nombre")
    vistas = db.query("SELECT table_name AS nombre FROM information_schema.views "
                      "WHERE table_schema = 'public' ORDER BY 1")
    triggers = db.query(
        "SELECT t.tgname AS nombre, c.relname AS tabla, p.proname AS funcion "
        "  FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN pg_proc p ON p.oid = t.tgfoid "
        " WHERE NOT t.tgisinternal ORDER BY c.relname, t.tgname")
    tablas = db.query("SELECT table_name AS nombre FROM information_schema.tables "
                      "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY 1")
    return jsonify({
        "tablas": tablas,
        "funciones": [r for r in rutinas if r["tipo"] == "funcion"],
        "procedimientos": [r for r in rutinas if r["tipo"] == "procedimiento"],
        "vistas": vistas,
        "triggers": triggers,
    })


@app.get("/api/state")
def api_state():
    """Estado completo que consume la interfaz web en una sola petición."""
    usuarios = db.query("SELECT * FROM v_perfil_usuario ORDER BY length(id), id")
    habs = db.query("""
        SELECT uh.usuario_id, h.id, h.nombre, h.categoria, uh.nivel,
               coalesce((SELECT array_agg(p.titulo ORDER BY p.fecha_inicio)
                           FROM proyecto_participante pp
                           JOIN proyecto_habilidad ph ON ph.proyecto_id = pp.proyecto_id
                           JOIN proyecto p ON p.id = pp.proyecto_id
                          WHERE pp.usuario_id = uh.usuario_id AND ph.habilidad_id = uh.habilidad_id),
                        ARRAY['Asociada al perfil']) AS proyectos
          FROM usuario_habilidad uh JOIN habilidad h ON h.id = uh.habilidad_id
         ORDER BY uh.nivel DESC, h.nombre""")
    conexiones = db.query("SELECT cuenta_a, cuenta_b FROM conexion")
    participaciones = db.query("SELECT usuario_id, proyecto_id FROM proyecto_participante")
    postulaciones = db.query("SELECT usuario_id, oferta_id FROM postulacion")

    ids_usuarios = {u["id"] for u in usuarios}
    for u in usuarios:
        u["habilidades"] = [{k: h[k] for k in ("id", "nombre", "categoria", "nivel", "proyectos")}
                            for h in habs if h["usuario_id"] == u["id"]]
        u["conexiones_ids"] = [c["cuenta_b"] if c["cuenta_a"] == u["id"] else c["cuenta_a"]
                               for c in conexiones if u["id"] in (c["cuenta_a"], c["cuenta_b"])
                               and (c["cuenta_b"] if c["cuenta_a"] == u["id"] else c["cuenta_a"]) in ids_usuarios]
        u["proyectos_ids"] = [p["proyecto_id"] for p in participaciones if p["usuario_id"] == u["id"]]
        u["postulaciones_ids"] = [p["oferta_id"] for p in postulaciones if p["usuario_id"] == u["id"]]
        u["avatar"] = u["avatar"] or avatar_de(u["nombre"])
        u.pop("creada_en", None)

    empresas = db.query("""
        SELECT e.id, e.nombre, e.sector,
               ci.nombre || coalesce(' / ' || e.modalidad_sede, '') AS ubicacion,
               e.descripcion, coalesce(e.logo_url, '') AS logo, e.color, c.username, c.email,
               coalesce((SELECT json_agg(json_build_object('id', u.id, 'nombre', u.nombre,
                                 'avatar', u.avatar_url, 'rol', u.rol_profesional) ORDER BY u.nombre)
                           FROM empleo em JOIN usuario u ON u.id = em.usuario_id
                          WHERE em.empresa_id = e.id AND em.fecha_fin IS NULL), '[]') AS empleados,
               coalesce((SELECT array_agg(o.id ORDER BY o.id) FROM oferta o WHERE o.empresa_id = e.id), '{}') AS ofertas_ids
          FROM empresa e JOIN cuenta c ON c.id = e.id LEFT JOIN ciudad ci ON ci.id = e.ciudad_id
         ORDER BY length(e.id), e.id""")
    for e in empresas:
        e["logo"] = e["logo"] or avatar_de(e["nombre"])

    habilidades = db.query("SELECT * FROM v_habilidades_demanda "
                           "ORDER BY demanda_ofertas DESC, uso_proyectos DESC, nombre")

    proyectos = db.query("""
        SELECT p.id, p.titulo, p.descripcion, to_char(p.fecha_inicio, 'YYYY-MM') AS fecha, p.estado,
               p.categoria, p.creador_id, cr.nombre AS creador_nombre,
               coalesce((SELECT json_agg(json_build_object('id', u.id, 'nombre', u.nombre, 'avatar', u.avatar_url,
                                 'rol_profesional', u.rol_profesional, 'rol_proyecto', pp.rol) ORDER BY pp.fecha_ingreso)
                           FROM proyecto_participante pp JOIN usuario u ON u.id = pp.usuario_id
                          WHERE pp.proyecto_id = p.id), '[]') AS participantes,
               coalesce((SELECT json_agg(json_build_object('id', h.id, 'nombre', h.nombre, 'categoria', h.categoria)
                                 ORDER BY h.nombre)
                           FROM proyecto_habilidad ph JOIN habilidad h ON h.id = ph.habilidad_id
                          WHERE ph.proyecto_id = p.id), '[]') AS habilidades
          FROM proyecto p LEFT JOIN usuario cr ON cr.id = p.creador_id
         ORDER BY length(p.id) DESC, p.id DESC""")

    ofertas = db.query("""
        SELECT o.id, o.titulo, o.modalidad, o.salario_texto AS salario, o.descripcion, o.activa,
               o.empresa_id, o.empresa_nombre, o.empresa_color,
               to_char(o.fecha_publicacion, 'YYYY-MM-DD') AS fecha_publicacion,
               coalesce((SELECT json_agg(json_build_object('id', h.id, 'nombre', h.nombre,
                                 'nivel_minimo', oh.nivel_minimo) ORDER BY h.nombre)
                           FROM oferta_habilidad oh JOIN habilidad h ON h.id = oh.habilidad_id
                          WHERE oh.oferta_id = o.id), '[]') AS habilidades_requeridas,
               coalesce((SELECT json_agg(json_build_object('id', u.id, 'nombre', u.nombre, 'avatar', u.avatar_url,
                                 'rol_profesional', u.rol_profesional, 'fecha', to_char(p.fecha, 'YYYY-MM-DD'),
                                 'estado', p.estado, 'cv_aplicado_url', coalesce(p.cv_aplicado_url, u.cv_url),
                                 'optimizado_ia', p.optimizado_ia) ORDER BY p.fecha)
                           FROM postulacion p JOIN usuario u ON u.id = p.usuario_id
                          WHERE p.oferta_id = o.id), '[]') AS postulantes
          FROM v_ofertas_detalle o
         ORDER BY length(o.id), o.id""")

    influencia = db.query("SELECT * FROM v_ranking_influencia ORDER BY score_influencia DESC, nombre")
    relacionados = db.query("""
        WITH elementos AS (
            SELECT ph.proyecto_id, 'Habilidad: ' || h.nombre AS elem
              FROM proyecto_habilidad ph JOIN habilidad h ON h.id = ph.habilidad_id
            UNION ALL
            SELECT pp.proyecto_id, 'Miembro: ' || u.nombre
              FROM proyecto_participante pp JOIN usuario u ON u.id = pp.usuario_id)
        SELECT p1.titulo AS proyecto_a, p2.titulo AS proyecto_b,
               array_agg(e1.elem ORDER BY e1.elem) AS elementos_comunes, count(*)::int AS total_comun
          FROM elementos e1
          JOIN elementos e2 ON e2.elem = e1.elem AND e1.proyecto_id < e2.proyecto_id
          JOIN proyecto p1 ON p1.id = e1.proyecto_id
          JOIN proyecto p2 ON p2.id = e2.proyecto_id
         GROUP BY p1.titulo, p2.titulo ORDER BY total_comun DESC, 1 LIMIT 8""")
    comunidades = db.query("""
        SELECT p.categoria AS comunidad, p.titulo AS nucleo_proyecto,
               (SELECT json_agg(json_build_object('id', u.id, 'nombre', u.nombre, 'avatar', u.avatar_url))
                  FROM proyecto_participante pp JOIN usuario u ON u.id = pp.usuario_id
                 WHERE pp.proyecto_id = p.id) AS miembros,
               coalesce((SELECT array_agg(h.nombre ORDER BY h.nombre) FROM proyecto_habilidad ph
                           JOIN habilidad h ON h.id = ph.habilidad_id WHERE ph.proyecto_id = p.id), '{}') AS tecnologias
          FROM proyecto p
         WHERE EXISTS (SELECT 1 FROM proyecto_participante pp WHERE pp.proyecto_id = p.id)
         ORDER BY p.fecha_inicio""")

    return jsonify({
        "usuarios": usuarios,
        "empresas": empresas,
        "habilidades": habilidades,
        "proyectos": proyectos,
        "ofertas": ofertas,
        "analytics": {
            "influencia": influencia,
            "proyectos_relacionados": relacionados,
            "comunidades": comunidades,
        },
    })


def avatar_de(nombre: str) -> str:
    from common import avatar_url
    return avatar_url(nombre)


def create_app():
    db.open_pool()
    graph.iniciar()
    return app


if __name__ == "__main__":
    create_app()
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), debug=debug, use_reloader=False)
