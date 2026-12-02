"""Cuentas: autenticación, registro y CRUD de usuarios y empresas."""
import os
import uuid

from flask import Blueprint, jsonify, request

import db
from common import (ALLOWED_DOC_EXTS, ALLOWED_IMAGE_EXTS, UPLOAD_FOLDER, actor, avatar_url, body,
                    ext_of, fail, field, ok, slug_username)

bp = Blueprint("cuentas", __name__)

PERFIL_SQL = ("SELECT id, nombre, rol_profesional, email, username, ubicacion, avatar, cv_url, bio, "
              "empresa_id, empresa_nombre, cargo_empresa FROM v_perfil_usuario WHERE id = %s")


# ---------------------------------------------------------------------------
# Autenticación (la contraseña se valida en PostgreSQL con fn_autenticar)
# ---------------------------------------------------------------------------
@bp.post("/api/auth/login")
def login():
    data = body()
    login_txt = (data.get("login") or data.get("email") or data.get("username") or "").strip()
    password = data.get("password") or ""
    rol = (data.get("rol") or "").strip()
    if not login_txt or not password:
        return fail("Escribe tu usuario o correo y tu contraseña.")
    cuenta = db.query_one("SELECT * FROM fn_autenticar(%s, %s)", [login_txt, password])
    if not cuenta:
        return fail("Usuario o contraseña incorrectos.", 401)
    esperado = {"user": "usuario", "company": "empresa", "admin": "admin"}.get(rol)
    if esperado and cuenta["tipo"] != esperado:
        etiquetas = {"usuario": "Profesional", "empresa": "Empresa", "admin": "Administrador"}
        return fail(f"Esta cuenta es de tipo {etiquetas[cuenta['tipo']]}; cambia de pestaña.", 403)
    return ok(cuenta=cuenta)


@bp.post("/api/auth/register")
def register():
    data = body()
    rol = (data.get("rol") or "profesional").lower()
    tipo = "empresa" if rol == "empresa" else "usuario"
    nombre = (data.get("nombre") or "").strip()
    username = slug_username(data.get("username") or nombre)
    password = (data.get("password") or "").strip()
    if len(username) < 3:
        return fail("El usuario debe tener al menos 3 caracteres (letras, números, punto o guion).")

    if tipo == "empresa":
        res = db.call(
            "CALL sp_registrar_cuenta(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL)",
            ["empresa", username, data.get("email"), password, nombre,
             data.get("ubicacion") or "Barranquilla, Colombia", data.get("sector"),
             data.get("descripcion") or f"Compañía especializada en {data.get('sector') or 'tecnología'}.",
             (data.get("logo") or data.get("avatar") or "").strip() or avatar_url(nombre),
             data.get("color")],
            actor=username)
        empresa = db.query_one(
            "SELECT e.id, e.nombre, e.sector, ci.nombre AS ubicacion, e.descripcion, e.color, "
            "       e.logo_url AS logo, c.username FROM empresa e JOIN cuenta c ON c.id = e.id "
            "  LEFT JOIN ciudad ci ON ci.id = e.ciudad_id WHERE e.id = %s", [res["p_id"]])
        return ok(tipo="empresa", empresa=empresa)

    email = (data.get("email") or f"{username}@nexus.dev").strip().lower()
    res = db.call(
        "CALL sp_registrar_cuenta(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL)",
        ["usuario", username, email, password, nombre,
         data.get("ubicacion") or "Barranquilla, Colombia", data.get("rol_profesional"),
         data.get("bio") or "Profesional en la red NexusPro.",
         (data.get("avatar") or "").strip() or avatar_url(nombre), None],
        actor=username)
    return ok(tipo="usuario", usuario=db.query_one(PERFIL_SQL, [res["p_id"]]))


# ---------------------------------------------------------------------------
# Usuarios (CRUD)
# ---------------------------------------------------------------------------
@bp.get("/api/usuarios")
def listar_usuarios():
    return jsonify({"usuarios": db.query(
        "SELECT id, nombre, rol_profesional, username, email, ubicacion, empresa_nombre, "
        "puntos_totales, num_conexiones, num_proyectos FROM v_perfil_usuario ORDER BY length(id), id")})


@bp.get("/api/usuarios/<uid>")
def ver_usuario(uid):
    perfil = db.query_one("SELECT * FROM v_perfil_usuario WHERE id = %s", [uid])
    if not perfil:
        return fail("Usuario no encontrado.", 404)
    perfil["habilidades"] = db.query(
        "SELECT h.id, h.nombre, h.categoria, uh.nivel, uh.es_manual FROM usuario_habilidad uh "
        "JOIN habilidad h ON h.id = uh.habilidad_id WHERE uh.usuario_id = %s ORDER BY uh.nivel DESC, h.nombre", [uid])
    perfil["proyectos"] = db.query(
        "SELECT p.id, p.titulo, pp.rol FROM proyecto_participante pp JOIN proyecto p ON p.id = pp.proyecto_id "
        "WHERE pp.usuario_id = %s ORDER BY p.fecha_inicio", [uid])
    return jsonify(perfil)


@bp.post("/api/usuarios")
def crear_usuario():
    data = body()
    nombre = (data.get("nombre") or "").strip()
    if not nombre:
        return fail("El nombre es obligatorio.")
    username = slug_username(data.get("username") or nombre)
    rol = (data.get("rol_profesional") or "Especialista").strip()
    empresa_id = data.get("empresa_id") or None
    with db.tx(actor()) as conn:
        res = conn.execute(
            "CALL sp_registrar_cuenta(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL)",
            ["usuario", username, data.get("email") or f"{username}@nexus.dev",
             data.get("password") or "nexus123", nombre, data.get("ubicacion") or "Barranquilla, Colombia",
             rol, data.get("bio") or "Profesional en la red NexusPro.", avatar_url(nombre), None]).fetchone()
        if empresa_id:
            conn.execute("INSERT INTO empleo (usuario_id, empresa_id, cargo) VALUES (%s, %s, %s)",
                         [res["p_id"], empresa_id, rol])
    return ok(201, id=res["p_id"], mensaje="Usuario creado correctamente")


@bp.put("/api/usuarios/<uid>")
def actualizar_usuario(uid):
    data = body()
    with db.tx(actor()) as conn:
        existe = conn.execute("SELECT 1 FROM usuario WHERE id = %s", [uid]).fetchone()
        if not existe:
            return fail("Usuario no encontrado.", 404)
        conn.execute(
            """UPDATE usuario SET
                   nombre          = coalesce(nullif(trim(%(nombre)s), ''), nombre),
                   rol_profesional = coalesce(nullif(trim(%(rol)s), ''), rol_profesional),
                   bio             = coalesce(%(bio)s, bio),
                   ciudad_id       = CASE WHEN %(ubicacion)s::text IS NULL THEN ciudad_id
                                          ELSE fn_ciudad_id(%(ubicacion)s) END
             WHERE id = %(uid)s""",
            {"uid": uid, "nombre": data.get("nombre"), "rol": data.get("rol_profesional"),
             "bio": data.get("bio"), "ubicacion": data.get("ubicacion") or None})
        conn.execute(
            """UPDATE cuenta SET
                   username = coalesce(nullif(%(username)s, ''), username),
                   email    = coalesce(nullif(lower(trim(%(email)s)), ''), email),
                   password_hash = CASE WHEN coalesce(%(password)s, '') = '' THEN password_hash
                                        ELSE crypt(%(password)s, gen_salt('bf', 8)) END
             WHERE id = %(uid)s""",
            {"uid": uid, "username": slug_username(data.get("username") or "") or None,
             "email": data.get("email"), "password": data.get("password")})

        if "empresa_id" in data:  # cambio de empleador
            nueva = data.get("empresa_id") or None
            actual = conn.execute("SELECT empresa_id FROM empleo WHERE usuario_id = %s AND fecha_fin IS NULL",
                                  [uid]).fetchone()
            if (actual or {}).get("empresa_id") != nueva:
                conn.execute("UPDATE empleo SET fecha_fin = CURRENT_DATE WHERE usuario_id = %s AND fecha_fin IS NULL",
                             [uid])
                if nueva:
                    conn.execute(
                        "INSERT INTO empleo (usuario_id, empresa_id, cargo) "
                        "SELECT id, %s, rol_profesional FROM usuario WHERE id = %s", [nueva, uid])
    return ok(mensaje="Usuario actualizado correctamente")


@bp.delete("/api/usuarios/<uid>")
def eliminar_usuario(uid):
    # ON DELETE CASCADE borra perfil, participaciones, postulaciones, mensajes, etc.
    filas = db.execute("DELETE FROM cuenta WHERE id = %s AND tipo = 'usuario' RETURNING id", [uid], actor=actor())
    if not filas:
        return fail("Usuario no encontrado.", 404)
    return ok(mensaje="Usuario eliminado exitosamente")


# ---------------------------------------------------------------------------
# Empresas (CRUD)
# ---------------------------------------------------------------------------
@bp.get("/api/empresas")
def listar_empresas():
    return jsonify({"empresas": db.query(
        "SELECT e.id, e.nombre, e.sector, ci.nombre AS ciudad, e.modalidad_sede, e.color, c.username, c.email, "
        "(SELECT count(*) FROM oferta o WHERE o.empresa_id = e.id AND o.activa)::int AS vacantes_abiertas "
        "FROM empresa e JOIN cuenta c ON c.id = e.id LEFT JOIN ciudad ci ON ci.id = e.ciudad_id "
        "ORDER BY length(e.id), e.id")})


@bp.post("/api/empresas")
def crear_empresa():
    data = body()
    nombre = (data.get("nombre") or "").strip()
    if not nombre:
        return fail("El nombre de la empresa es obligatorio.")
    username = slug_username(data.get("username") or nombre)
    res = db.call(
        "CALL sp_registrar_cuenta(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL)",
        ["empresa", username, data.get("email"), data.get("password") or "nexus123", nombre,
         data.get("ubicacion") or "Barranquilla, Colombia", data.get("sector"), data.get("descripcion"),
         avatar_url(nombre), data.get("color")],
        actor=actor())
    return ok(201, id=res["p_id"], username=username, mensaje="Empresa registrada exitosamente")


@bp.put("/api/empresas/<eid>")
def actualizar_empresa(eid):
    data = body()
    filas = db.execute(
        """UPDATE empresa SET
               nombre      = coalesce(nullif(trim(%(nombre)s), ''), nombre),
               sector      = coalesce(nullif(trim(%(sector)s), ''), sector),
               descripcion = coalesce(%(descripcion)s, descripcion),
               color       = coalesce(nullif(%(color)s, ''), color),
               ciudad_id   = CASE WHEN %(ubicacion)s::text IS NULL THEN ciudad_id ELSE fn_ciudad_id(%(ubicacion)s) END,
               modalidad_sede = CASE WHEN %(ubicacion)s::text ILIKE '%%remoto%%' THEN 'Remoto'
                                     WHEN %(ubicacion)s::text ILIKE '%%brido%%' THEN 'Híbrido'
                                     WHEN %(ubicacion)s::text IS NULL THEN modalidad_sede
                                     ELSE 'Presencial' END
         WHERE id = %(eid)s RETURNING id""",
        {"eid": eid, "nombre": data.get("nombre"), "sector": data.get("sector"),
         "descripcion": data.get("descripcion"), "color": data.get("color"),
         "ubicacion": data.get("ubicacion") or None},
        actor=actor())
    if not filas:
        return fail("Empresa no encontrada.", 404)
    return ok(mensaje="Empresa actualizada exitosamente")


@bp.delete("/api/empresas/<eid>")
def eliminar_empresa(eid):
    filas = db.execute("DELETE FROM cuenta WHERE id = %s AND tipo = 'empresa' RETURNING id", [eid], actor=actor())
    if not filas:
        return fail("Empresa no encontrada.", 404)
    return ok(mensaje="Empresa eliminada exitosamente")


# ---------------------------------------------------------------------------
# Archivos del perfil (avatar y hoja de vida)
# ---------------------------------------------------------------------------
def _guardar_archivo(campo: str, permitidas: set, carpeta: str, prefijo: str):
    archivo = request.files.get(campo)
    if not archivo or not archivo.filename:
        return None, fail("No se envió ningún archivo.")
    ext = ext_of(archivo.filename)
    if ext not in permitidas:
        return None, fail(f"Extensión no permitida. Formatos admitidos: {', '.join(sorted(permitidas))}.")
    nombre = f"{prefijo}_{uuid.uuid4().hex[:6]}.{ext}"
    archivo.save(os.path.join(UPLOAD_FOLDER, carpeta, nombre))
    return f"/static/uploads/{carpeta}/{nombre}", None


@bp.post("/api/usuarios/<uid>/avatar")
def subir_avatar(uid):
    url, err = _guardar_archivo("avatar", ALLOWED_IMAGE_EXTS, "avatars", f"avatar_{uid}")
    if err:
        return err
    db.execute("UPDATE usuario SET avatar_url = %s WHERE id = %s", [url, uid])
    return ok(avatar_url=url)


@bp.post("/api/usuarios/<uid>/cv")
def subir_cv(uid):
    url, err = _guardar_archivo("cv", ALLOWED_DOC_EXTS, "resumes", f"cv_{uid}")
    if err:
        return err
    db.execute("UPDATE usuario SET cv_url = %s WHERE id = %s", [url, uid])
    return ok(cv_url=url)


# ---------------------------------------------------------------------------
# Habilidades declaradas por el usuario y evidencias de portafolio
# ---------------------------------------------------------------------------
@bp.post("/api/usuarios/<uid>/habilidades")
def agregar_habilidad_usuario(uid):
    hid = body().get("habilidad_id")
    if not hid:
        return fail("habilidad_id es requerida.")
    db.execute(
        "INSERT INTO usuario_habilidad (usuario_id, habilidad_id, nivel, es_manual) VALUES (%s, %s, 1, true) "
        "ON CONFLICT (usuario_id, habilidad_id) DO UPDATE SET es_manual = true", [uid, hid], actor=actor())
    return ok(mensaje="Habilidad añadida exitosamente")


@bp.delete("/api/usuarios/<uid>/habilidades/<hid>")
def quitar_habilidad_usuario(uid, hid):
    with db.tx(actor()) as conn:
        conn.execute("UPDATE usuario_habilidad SET es_manual = false WHERE usuario_id = %s AND habilidad_id = %s",
                     [uid, hid])
        conn.execute("SELECT fn_recalcular_niveles(%s)", [uid])
        sigue = conn.execute("SELECT nivel FROM usuario_habilidad WHERE usuario_id = %s AND habilidad_id = %s",
                             [uid, hid]).fetchone()
    if sigue:
        return ok(mensaje="La habilidad se mantiene porque está respaldada por tus proyectos.")
    return ok(mensaje="Habilidad removida")


@bp.route("/api/usuarios/<uid>/evidencias", methods=["GET", "POST"])
def evidencias(uid):
    if request.method == "GET":
        return jsonify({"evidencias": db.query(
            "SELECT ev.id, ev.titulo, ev.descripcion, ev.imagen_url, to_char(ev.fecha, 'YYYY-MM-DD') AS fecha, "
            "       h.id AS habilidad_id, h.nombre AS habilidad_nombre "
            "  FROM evidencia ev LEFT JOIN habilidad h ON h.id = ev.habilidad_id "
            " WHERE ev.usuario_id = %s ORDER BY ev.fecha DESC, ev.id DESC", [uid])})

    imagen_url = ""
    if request.files.get("imagen") and request.files["imagen"].filename:
        url, err = _guardar_archivo("imagen", ALLOWED_IMAGE_EXTS, "portfolio", f"evidencia_{uid}")
        if err:
            return err
        imagen_url = url
    imagen_url = imagen_url or field("imagen_url") or "/static/img/seed/evidencia1.png"
    fila = db.execute(
        "INSERT INTO evidencia (usuario_id, habilidad_id, titulo, descripcion, imagen_url) "
        "VALUES (%s, nullif(%s, ''), %s, %s, %s) RETURNING id",
        [uid, field("habilidad_id") or "", field("titulo") or "Evidencia profesional",
         field("descripcion") or "", imagen_url], actor=actor())
    return ok(201, id=fila[0]["id"], imagen_url=imagen_url)
