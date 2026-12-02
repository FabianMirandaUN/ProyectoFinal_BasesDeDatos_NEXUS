"""Red profesional: proyectos, habilidades, vacantes, contratación, recomendaciones y grafo."""
import json
import os
import re
import uuid

from flask import Blueprint, jsonify, request

import cv
import db
import graph
from common import DEFAULT_CV, UPLOAD_FOLDER, actor, body, fail, ok, parse_salario

bp = Blueprint("red", __name__)


# ---------------------------------------------------------------------------
# Catálogo de habilidades
# ---------------------------------------------------------------------------
@bp.get("/api/habilidades")
def listar_habilidades():
    return jsonify({"habilidades": db.query(
        "SELECT * FROM v_habilidades_demanda ORDER BY demanda_ofertas DESC, nombre")})


@bp.post("/api/habilidades")
def crear_habilidad():
    data = body()
    nombre = (data.get("nombre") or "").strip()
    if not nombre:
        return fail("El nombre de la habilidad es obligatorio.")
    existente = db.query_one("SELECT id FROM habilidad WHERE fn_normalizar(nombre) = fn_normalizar(%s)", [nombre])
    if existente:
        return fail(f'La habilidad "{nombre}" ya existe en el catálogo.', 409)
    fila = db.execute("INSERT INTO habilidad (nombre, categoria) VALUES (%s, %s) RETURNING id",
                      [nombre, (data.get("categoria") or "General").strip()], actor=actor())
    return ok(201, id=fila[0]["id"], mensaje="Habilidad agregada al catálogo")


# ---------------------------------------------------------------------------
# Proyectos (CRUD) — las altas y cambios pasan por procedimientos almacenados
# ---------------------------------------------------------------------------
@bp.get("/api/proyectos")
def listar_proyectos():
    return jsonify({"proyectos": db.query(
        "SELECT p.id, p.titulo, p.categoria, p.estado, to_char(p.fecha_inicio, 'YYYY-MM') AS fecha, "
        "       p.creador_id, (SELECT count(*) FROM proyecto_participante pp WHERE pp.proyecto_id = p.id)::int AS participantes "
        "  FROM proyecto p ORDER BY p.fecha_inicio DESC")})


@bp.post("/api/proyectos")
def crear_proyecto():
    data = body()
    res = db.call(
        "CALL sp_crear_proyecto(%s, %s, %s, %s, %s::varchar[], %s::varchar[], NULL)",
        [data.get("titulo"), data.get("descripcion"), data.get("categoria"), data.get("creador_id"),
         data.get("participantes_ids") or [], data.get("habilidades_ids") or []],
        actor=data.get("creador_id") or actor())
    return ok(201, id=res["p_id"], mensaje="Proyecto creado; niveles de habilidad recalculados por trigger")


@bp.put("/api/proyectos/<pid>")
def actualizar_proyecto(pid):
    data = body()
    db.call(
        "CALL sp_actualizar_proyecto(%s, %s, %s, %s, %s, %s, %s::varchar[], %s::varchar[])",
        [pid, data.get("user_id"), data.get("user_role") == "admin", data.get("titulo"),
         data.get("descripcion"), data.get("categoria"),
         data.get("participantes_ids") or [], data.get("habilidades_ids") or []],
        actor=data.get("user_id") or actor())
    return ok(mensaje="Proyecto actualizado")


@bp.delete("/api/proyectos/<pid>")
def eliminar_proyecto(pid):
    data = body()
    usuario = data.get("user_id") or request.args.get("user_id")
    es_admin = (data.get("user_role") or request.args.get("user_role")) == "admin"
    with db.tx(usuario or actor()) as conn:
        p = conn.execute("SELECT creador_id FROM proyecto WHERE id = %s FOR UPDATE", [pid]).fetchone()
        if not p:
            return fail("Proyecto no encontrado.", 404)
        if not es_admin and p["creador_id"] != usuario:
            return fail("Solo el creador del proyecto o un administrador pueden eliminarlo.", 403)
        conn.execute("DELETE FROM proyecto WHERE id = %s", [pid])
    return ok(mensaje="Proyecto eliminado")


@bp.post("/api/proyectos/<pid>/participante")
def agregar_participante(pid):
    data = body()
    if not data.get("usuario_id"):
        return fail("usuario_id es requerido.")
    db.execute(
        "INSERT INTO proyecto_participante (proyecto_id, usuario_id, rol) VALUES (%s, %s, %s) "
        "ON CONFLICT (proyecto_id, usuario_id) DO UPDATE SET rol = EXCLUDED.rol",
        [pid, data["usuario_id"], (data.get("rol") or "Colaborador").strip() or "Colaborador"],
        actor=actor())
    niveles = db.query(
        "SELECT h.nombre, uh.nivel FROM usuario_habilidad uh JOIN habilidad h ON h.id = uh.habilidad_id "
        "JOIN proyecto_habilidad ph ON ph.habilidad_id = uh.habilidad_id AND ph.proyecto_id = %s "
        "WHERE uh.usuario_id = %s ORDER BY h.nombre", [pid, data["usuario_id"]])
    return ok(201, mensaje="Colaborador añadido; su nivel se actualizó automáticamente", niveles=niveles)


@bp.delete("/api/proyectos/<pid>/participante/<uid>")
def quitar_participante(pid, uid):
    db.execute("DELETE FROM proyecto_participante WHERE proyecto_id = %s AND usuario_id = %s", [pid, uid],
               actor=actor())
    return ok(mensaje="Participante retirado del proyecto")


# ---------------------------------------------------------------------------
# Vacantes, postulaciones y contratación
# ---------------------------------------------------------------------------
@bp.get("/api/ofertas")
def listar_ofertas():
    solo_activas = request.args.get("activas") == "1"
    return jsonify({"ofertas": db.query(
        "SELECT id, titulo, empresa_id, empresa_nombre, modalidad, salario, salario_texto, activa, "
        "       to_char(fecha_publicacion, 'YYYY-MM-DD') AS fecha_publicacion, num_postulantes, contratado_id "
        "  FROM v_ofertas_detalle WHERE (NOT %s OR activa) ORDER BY fecha_publicacion DESC", [solo_activas])})


@bp.get("/api/ofertas/<oid>")
def ver_oferta(oid):
    oferta = db.query_one("SELECT * FROM v_ofertas_detalle WHERE id = %s", [oid])
    if not oferta:
        return fail("Vacante no encontrada.", 404)
    oferta["habilidades_requeridas"] = db.query(
        "SELECT h.id, h.nombre, oh.nivel_minimo FROM oferta_habilidad oh JOIN habilidad h ON h.id = oh.habilidad_id "
        "WHERE oh.oferta_id = %s ORDER BY h.nombre", [oid])
    return jsonify(oferta)


@bp.post("/api/ofertas")
def crear_oferta():
    data = body()
    res = db.call(
        "CALL sp_publicar_oferta(%s, %s, %s, %s, %s, %s::varchar[], NULL)",
        [data.get("empresa_id"), data.get("titulo"), data.get("modalidad"),
         parse_salario(data.get("salario")), data.get("descripcion"), data.get("habilidades_ids") or []],
        actor=data.get("empresa_id") or actor())
    return ok(201, id=res["p_id"])


@bp.put("/api/ofertas/<oid>")
def actualizar_oferta(oid):
    data = body()
    filas = db.execute(
        """UPDATE oferta SET
               titulo      = coalesce(nullif(trim(%(titulo)s), ''), titulo),
               modalidad   = coalesce(nullif(trim(%(modalidad)s), ''), modalidad),
               salario     = coalesce(%(salario)s, salario),
               descripcion = coalesce(%(descripcion)s, descripcion),
               activa      = coalesce(%(activa)s, activa),
               fecha_cierre = CASE WHEN %(activa)s IS FALSE THEN CURRENT_DATE
                                   WHEN %(activa)s IS TRUE THEN NULL ELSE fecha_cierre END
         WHERE id = %(oid)s RETURNING id""",
        {"oid": oid, "titulo": data.get("titulo"), "modalidad": data.get("modalidad"),
         "salario": parse_salario(data.get("salario")), "descripcion": data.get("descripcion"),
         "activa": data.get("activa")},
        actor=actor())
    if not filas:
        return fail("Vacante no encontrada.", 404)
    return ok(mensaje="Vacante actualizada")


@bp.delete("/api/ofertas/<oid>")
def eliminar_oferta(oid):
    filas = db.execute("DELETE FROM oferta WHERE id = %s RETURNING id", [oid], actor=actor())
    if not filas:
        return fail("Vacante no encontrada.", 404)
    return ok(mensaje="Vacante eliminada")


@bp.get("/api/ofertas/<oid>/candidatos")
def candidatos_oferta(oid):
    """Lectura directa de la vista v_candidatos_oferta (útil para la demo de la API)."""
    return jsonify({"candidatos": db.query(
        "SELECT usuario_id AS id, nombre, match_pct, score_total, habs_cumplidas, detalle_habs, "
        "       contactos_internos, postulado, estado_postulacion "
        "  FROM v_candidatos_oferta WHERE oferta_id = %s ORDER BY score_total DESC", [oid])})


@bp.post("/api/postular")
def postular():
    data = body()
    uid, oid = data.get("usuario_id"), data.get("oferta_id")
    if not uid or not oid:
        return fail("Faltan datos de la postulación (usuario_id y oferta_id).")
    if not db.query_one("SELECT 1 FROM usuario WHERE id = %s", [uid]):
        return fail("Solo perfiles profesionales pueden postularse a vacantes.", 403)
    # El trigger trg_validar_postulacion decide si la postulación es válida
    fila = db.execute(
        "INSERT INTO postulacion (usuario_id, oferta_id, cv_aplicado_url, optimizado_ia) "
        "VALUES (%s, %s, coalesce(%s, (SELECT cv_url FROM usuario WHERE id = %s)), %s) "
        "ON CONFLICT (usuario_id, oferta_id) DO UPDATE "
        "   SET cv_aplicado_url = EXCLUDED.cv_aplicado_url, optimizado_ia = EXCLUDED.optimizado_ia "
        "RETURNING cv_aplicado_url, estado",
        [uid, oid, data.get("cv_aplicado_url"), uid, bool(data.get("optimizado_ia", False))],
        actor=uid)
    return ok(cv_aplicado_url=fila[0]["cv_aplicado_url"], estado=fila[0]["estado"])


@bp.delete("/api/postular")
def cancelar_postulacion():
    data = body()
    if not data.get("usuario_id") or not data.get("oferta_id"):
        return fail("Faltan datos.")
    db.execute("DELETE FROM postulacion WHERE usuario_id = %s AND oferta_id = %s",
               [data["usuario_id"], data["oferta_id"]], actor=data["usuario_id"])
    return ok()


@bp.post("/api/contratar")
def contratar():
    data = body()
    uid, eid, oid = data.get("usuario_id"), data.get("empresa_id"), data.get("oferta_id")
    if not uid or not eid or not oid:
        return fail("Datos incompletos (usuario_id, empresa_id y oferta_id).")
    res = db.call("CALL sp_contratar_candidato(%s, %s, %s, NULL)", [uid, eid, oid], actor=eid)
    return ok(cargo=res["p_cargo"])


# ---------------------------------------------------------------------------
# Recomendaciones (funciones y vistas de la BD)
# ---------------------------------------------------------------------------
@bp.get("/api/recomendaciones/usuario/<uid>")
def recomendaciones_usuario(uid):
    ofertas = db.query("""
        SELECT o.id AS oferta_id, o.titulo, o.salario_texto AS salario, o.modalidad,
               o.empresa_nombre AS empresa, o.empresa_color,
               fn_porcentaje_match(%(u)s, o.id) AS match_pct,
               coalesce(array_agg(h.nombre || ' (Niv.' || uh.nivel || ')' ORDER BY uh.nivel DESC)
                        FILTER (WHERE uh.habilidad_id IS NOT NULL), '{}') AS habilidades_coincidentes,
               array_agg(h.nombre ORDER BY h.nombre) AS todas_requeridas,
               coalesce(sum(uh.nivel), 0)::int AS puntos_aportados,
               EXISTS (SELECT 1 FROM postulacion p WHERE p.usuario_id = %(u)s AND p.oferta_id = o.id) AS ya_postulado
          FROM v_ofertas_detalle o
          JOIN oferta_habilidad oh ON oh.oferta_id = o.id
          JOIN habilidad h ON h.id = oh.habilidad_id
          LEFT JOIN usuario_habilidad uh ON uh.habilidad_id = oh.habilidad_id AND uh.usuario_id = %(u)s
         WHERE o.activa
           AND NOT EXISTS (SELECT 1 FROM empleo em WHERE em.usuario_id = %(u)s
                              AND em.empresa_id = o.empresa_id AND em.fecha_fin IS NULL)
         GROUP BY o.id, o.titulo, o.salario_texto, o.modalidad, o.empresa_nombre, o.empresa_color
        HAVING count(uh.habilidad_id) > 0
         ORDER BY match_pct DESC, puntos_aportados DESC""", {"u": uid})

    contactos = db.query("""
        WITH mis_contactos AS (
            SELECT CASE WHEN cuenta_a = %(u)s THEN cuenta_b ELSE cuenta_a END AS id
              FROM conexion WHERE %(u)s IN (cuenta_a, cuenta_b))
        SELECT o.id, o.nombre, o.rol_profesional, o.avatar_url AS avatar,
               coalesce((SELECT array_agg(c.nombre ORDER BY c.nombre) FROM usuario c
                          WHERE c.id IN (SELECT id FROM mis_contactos)
                            AND EXISTS (SELECT 1 FROM conexion x WHERE (x.cuenta_a, x.cuenta_b) IN
                                        ((LEAST(c.id, o.id), GREATEST(c.id, o.id))))), '{}') AS amigos_en_comun,
               coalesce((SELECT array_agg(h.nombre ORDER BY h.nombre) FROM usuario_habilidad a
                           JOIN usuario_habilidad b ON b.habilidad_id = a.habilidad_id AND b.usuario_id = o.id
                           JOIN habilidad h ON h.id = a.habilidad_id
                          WHERE a.usuario_id = %(u)s), '{}') AS habs_en_comun
          FROM usuario o
         WHERE o.id <> %(u)s
           AND o.id NOT IN (SELECT id FROM mis_contactos)
           AND NOT EXISTS (SELECT 1 FROM solicitud_conexion s WHERE s.estado = 'pendiente'
                              AND LEAST(s.de_id, s.para_id) = LEAST(%(u)s, o.id)
                              AND GREATEST(s.de_id, s.para_id) = GREATEST(%(u)s, o.id))""", {"u": uid})
    for c in contactos:
        c["num_comun"] = len(c["amigos_en_comun"])
        c["num_habs"] = len(c["habs_en_comun"])
        c["afinidad"] = c["num_comun"] * 20 + c["num_habs"] * 15
    contactos = sorted([c for c in contactos if c["num_comun"] or c["num_habs"]],
                       key=lambda c: (-c["afinidad"], c["nombre"]))
    return jsonify({"ofertas_recomendadas": ofertas, "contactos_recomendados": contactos})


@bp.get("/api/recomendaciones/oferta/<oid>")
def recomendaciones_oferta(oid):
    return jsonify({"candidatos": db.query(
        "SELECT usuario_id AS id, nombre, rol_profesional, avatar, ubicacion, match_pct, detalle_habs, "
        "       puntos_proyectos, contactos_internos, num_contactos_internos, postulado, estado_postulacion, "
        "       cv_aplicado_url, optimizado_ia, trabaja_en_empresa, score_total "
        "  FROM v_candidatos_oferta WHERE oferta_id = %s ORDER BY score_total DESC, nombre", [oid])})


@bp.get("/api/talento/top")
def talento_top():
    hid = (request.args.get("habilidad_id") or "").strip()
    ciudad = (request.args.get("ciudad") or "").strip()
    nivel_min = request.args.get("nivel_min", 1, type=int)
    ranking = db.query("""
        SELECT DISTINCT ON (u.id)
               u.id, u.nombre, u.rol_profesional AS rol, u.avatar_url AS avatar,
               ci.nombre || ', ' || ci.pais AS ubicacion,
               h.id AS habilidad_id, h.nombre AS habilidad_nombre, uh.nivel AS nivel_habilidad,
               (SELECT count(*) FROM proyecto_participante pp WHERE pp.usuario_id = u.id)::int AS proyectos_con_habilidad,
               (SELECT count(*) FROM conexion c WHERE u.id IN (c.cuenta_a, c.cuenta_b))::int AS total_conexiones
          FROM usuario_habilidad uh
          JOIN usuario u ON u.id = uh.usuario_id
          JOIN habilidad h ON h.id = uh.habilidad_id
          LEFT JOIN ciudad ci ON ci.id = u.ciudad_id
         WHERE (%(h)s = '' OR h.id = %(h)s)
           AND (%(c)s = '' OR fn_normalizar(ci.nombre) LIKE '%%' || fn_normalizar(%(c)s) || '%%')
           AND uh.nivel >= %(n)s
         ORDER BY u.id, uh.nivel DESC""", {"h": hid, "c": ciudad, "n": nivel_min})
    for r in ranking:
        r["score_talento"] = r["nivel_habilidad"] * 50 + r["proyectos_con_habilidad"] * 30 + r["total_conexiones"] * 5
    ranking.sort(key=lambda r: (-r["score_talento"], -r["nivel_habilidad"]))
    return jsonify({"habilidad_id": hid, "ciudad": ciudad.lower(), "nivel_min": nivel_min, "ranking": ranking})


# ---------------------------------------------------------------------------
# Hoja de vida adaptada a una vacante (Gemini opcional)
# ---------------------------------------------------------------------------
@bp.post("/api/ofertas/<oid>/optimizar-cv")
def optimizar_cv(oid):
    uid = body().get("usuario_id")
    if not uid:
        return fail("usuario_id es requerido.")
    candidato = db.query_one("SELECT id, nombre, rol_profesional, email, ubicacion, bio, cv_url "
                             "FROM v_perfil_usuario WHERE id = %s", [uid])
    if not candidato:
        return fail("Solo perfiles profesionales pueden generar u optimizar hojas de vida.", 403)
    oferta = db.query_one("SELECT o.titulo, o.modalidad, o.salario_texto AS salario, o.descripcion, "
                          "o.empresa_nombre AS empresa FROM v_ofertas_detalle o WHERE o.id = %s", [oid])
    if not oferta:
        return fail("Vacante no encontrada.", 404)
    oferta["requerimientos"] = [r["nombre"] for r in db.query(
        "SELECT h.nombre FROM oferta_habilidad oh JOIN habilidad h ON h.id = oh.habilidad_id WHERE oh.oferta_id = %s",
        [oid])]
    candidato["habilidades"] = db.query(
        "SELECT h.nombre, uh.nivel FROM usuario_habilidad uh JOIN habilidad h ON h.id = uh.habilidad_id "
        "WHERE uh.usuario_id = %s ORDER BY uh.nivel DESC", [uid])
    candidato["proyectos"] = db.query(
        "SELECT p.titulo, p.categoria, p.descripcion, pp.rol, "
        "       coalesce(array_agg(h.nombre) FILTER (WHERE h.id IS NOT NULL), '{}') AS habilidades "
        "  FROM proyecto_participante pp JOIN proyecto p ON p.id = pp.proyecto_id "
        "  LEFT JOIN proyecto_habilidad ph ON ph.proyecto_id = p.id LEFT JOIN habilidad h ON h.id = ph.habilidad_id "
        " WHERE pp.usuario_id = %s GROUP BY p.id, p.titulo, p.categoria, p.descripcion, pp.rol "
        " ORDER BY p.fecha_inicio DESC", [uid])

    motor = "plantilla"
    contenido = None
    if cv.GEMINI_API_KEY:
        try:
            prompt = (
                "Eres un reclutador técnico senior. Reescribe la hoja de vida para la vacante sin inventar "
                "datos. Responde SOLO con JSON con las claves titular_profesional, perfil_ejecutivo, "
                "experiencia_y_proyectos_destacados[{titulo, rol_o_empresa, logros[]}], "
                "habilidades_priorizadas[], educacion_y_certificaciones[].\n"
                f"CV original: {cv.extract_text_from_pdf(candidato.get('cv_url') or '') or 'no adjunto'}\n"
                f"Datos verificados: {json.dumps({'habilidades': candidato['habilidades'], 'proyectos': candidato['proyectos'], 'bio': candidato.get('bio')}, ensure_ascii=False, default=str)}\n"
                f"Vacante: {json.dumps(oferta, ensure_ascii=False, default=str)}")
            texto = cv.call_gemini(prompt)
            m = re.search(r"\{.*\}", texto, re.DOTALL)
            contenido = json.loads(m.group(0) if m else texto)
            motor = "gemini"
        except Exception:
            contenido = None
    if contenido is None:
        contenido = cv.contenido_sin_ia(candidato, oferta)

    nombre = f"cv_optimizado_{uid}_{oid}_{uuid.uuid4().hex[:4]}.pdf"
    cv.generate_styled_resume_pdf(os.path.join(UPLOAD_FOLDER, "resumes", nombre),
                                  candidate_info=candidato, vacancy_info=oferta, ai_data=contenido)
    return ok(cv_url=f"/static/uploads/resumes/{nombre}", filename=nombre, motor=motor,
              mensaje="Hoja de vida adaptada a la vacante.")


# ---------------------------------------------------------------------------
# Consultas de grafo (Neo4j con respaldo en PostgreSQL)
# ---------------------------------------------------------------------------
@bp.get("/api/graph/estado")
def grafo_estado():
    return jsonify(graph.estado())


@bp.post("/api/graph/sincronizar")
def grafo_sincronizar():
    exito = graph.sincronizar()
    return jsonify({"ok": exito, **graph.estado()}), (200 if exito else 503)


@bp.get("/api/graph/shortest-path")
def shortest_path():
    origen = request.args.get("from_id", "U1")
    destino = request.args.get("to_id", "E4")
    if origen == destino:
        return jsonify({"encontrado": False, "mensaje": "Selecciona dos nodos distintos para calcular la ruta."})
    nodos, rels, motor = graph.ruta_mas_corta(origen, destino, max_saltos=8)
    if not nodos:
        return jsonify({"encontrado": False, "motor": motor, "mensaje": "No existe un camino entre estos dos nodos."})
    return jsonify({"encontrado": True, "nodos": nodos, "relaciones": rels, "saltos": len(rels), "motor": motor})


@bp.get("/api/usuarios/<uid>/camino-conexion")
def camino_conexion(uid):
    otro = request.args.get("otro_id")
    if not otro or otro == uid:
        return jsonify({"grado": 0, "camino": [], "descripcion": "Mismo usuario"})
    nodos, rels, motor = graph.ruta_mas_corta(uid, otro, max_saltos=6, solo_conexiones=True)
    if not nodos:
        return jsonify({"grado": None, "camino": [], "motor": motor,
                        "descripcion": "Sin conexión en la red cercana (más de 6 grados)"})
    grado = len(rels)
    camino = [{"id": n["id"], "nombre": n["nombre"], "avatar": n.get("avatar")} for n in nodos]
    if grado == 1:
        desc = "Contacto directo (1er grado)"
    elif grado == 2:
        desc = f"Conexión de 2º grado a través de {camino[1]['nombre']}"
    else:
        desc = f"Conexión de {grado}º grado a través de {camino[1]['nombre']} y otros miembros"
    return jsonify({"grado": grado, "camino": camino, "descripcion": desc, "motor": motor})


@bp.get("/api/graph/comparar")
def comparar():
    u1 = request.args.get("u1", "U1")
    u2 = request.args.get("u2", "U5")
    comunes = db.query("""
        SELECT u.id, u.nombre, u.rol_profesional AS rol, u.avatar_url AS avatar FROM usuario u
         WHERE u.id NOT IN (%(a)s, %(b)s)
           AND EXISTS (SELECT 1 FROM conexion c WHERE (c.cuenta_a, c.cuenta_b) = (LEAST(u.id, %(a)s), GREATEST(u.id, %(a)s)))
           AND EXISTS (SELECT 1 FROM conexion c WHERE (c.cuenta_a, c.cuenta_b) = (LEAST(u.id, %(b)s), GREATEST(u.id, %(b)s)))
         ORDER BY u.nombre""", {"a": u1, "b": u2})
    habs = db.query("""
        SELECT h.id, h.nombre, h.categoria, a.nivel AS nivel_u1, b.nivel AS nivel_u2
          FROM usuario_habilidad a JOIN usuario_habilidad b ON b.habilidad_id = a.habilidad_id
          JOIN habilidad h ON h.id = a.habilidad_id
         WHERE a.usuario_id = %s AND b.usuario_id = %s AND a.usuario_id <> b.usuario_id ORDER BY h.nombre""", [u1, u2])
    proys = db.query("""
        SELECT p.id, p.titulo, p.categoria FROM proyecto p
         WHERE EXISTS (SELECT 1 FROM proyecto_participante x WHERE x.proyecto_id = p.id AND x.usuario_id = %s)
           AND EXISTS (SELECT 1 FROM proyecto_participante y WHERE y.proyecto_id = p.id AND y.usuario_id = %s)
           AND %s <> %s""", [u1, u2, u1, u2])
    return jsonify({"contactos_comunes": comunes, "habilidades_comunes": habs, "proyectos_comunes": proys})


@bp.get("/api/usuarios/<uid>/cerca")
def usuarios_cerca(uid):
    return jsonify({"usuarios_cerca": db.query("""
        SELECT o.id, o.nombre, o.rol_profesional, o.avatar_url AS avatar, ci.nombre || ', ' || ci.pais AS ubicacion,
               coalesce((SELECT array_agg(h.nombre ORDER BY h.nombre) FROM usuario_habilidad a
                           JOIN usuario_habilidad b ON b.habilidad_id = a.habilidad_id AND b.usuario_id = o.id
                           JOIN habilidad h ON h.id = a.habilidad_id WHERE a.usuario_id = %(u)s), '{}') AS habilidades_comunes,
               (SELECT count(*) FROM usuario_habilidad a JOIN usuario_habilidad b
                   ON b.habilidad_id = a.habilidad_id AND b.usuario_id = o.id WHERE a.usuario_id = %(u)s)::int AS num_habs_comunes
          FROM usuario yo
          JOIN usuario o ON o.ciudad_id = yo.ciudad_id AND o.id <> yo.id
          LEFT JOIN ciudad ci ON ci.id = o.ciudad_id
         WHERE yo.id = %(u)s
           AND NOT EXISTS (SELECT 1 FROM conexion c WHERE (c.cuenta_a, c.cuenta_b) = (LEAST(o.id, yo.id), GREATEST(o.id, yo.id)))
           AND NOT EXISTS (SELECT 1 FROM solicitud_conexion s WHERE s.estado = 'pendiente'
                              AND LEAST(s.de_id, s.para_id) = LEAST(o.id, yo.id)
                              AND GREATEST(s.de_id, s.para_id) = GREATEST(o.id, yo.id))
         ORDER BY num_habs_comunes DESC, o.nombre""", {"u": uid})})
