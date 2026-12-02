"""Prueba de punta a punta de la API (se ejecuta contra la app corriendo).

Uso:  python tests/test_api.py            (por defecto http://localhost:8000)
      BASE_URL=http://localhost:8000 python tests/test_api.py

Restaura los datos de demo al inicio y al final.
"""
import os
import sys

import requests

BASE = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
S = requests.Session()
fallos = 0


def check(nombre, cond, detalle=""):
    global fallos
    print(("  ✔ " if cond else "  ✘ ") + nombre + ("" if cond else f"  → {detalle}"))
    if not cond:
        fallos += 1


def get(path, **kw):
    return S.get(BASE + path, timeout=30, **kw)


def post(path, json=None, **kw):
    return S.post(BASE + path, json=json, timeout=60, **kw)


def put(path, json=None):
    return S.put(BASE + path, json=json, timeout=30)


def delete(path, json=None):
    return S.delete(BASE + path, json=json, timeout=30)


print("0. Salud y restauración de datos")
r = get("/api/salud"); check("GET /api/salud", r.ok and "PostgreSQL" in r.json()["postgresql"], r.text)
r = post("/api/seed"); check("POST /api/seed restaura la demo", r.ok, r.text)

print("1. Estado general")
st = get("/api/state").json()
check("12 usuarios, 5 empresas, 7 proyectos, 7 ofertas",
      (len(st["usuarios"]), len(st["empresas"]), len(st["proyectos"]), len(st["ofertas"])) == (12, 5, 7, 7))
u1 = next(u for u in st["usuarios"] if u["id"] == "U1")
check("El estado no expone contraseñas", "password" not in u1 and "password_hash" not in u1)
check("Niveles calculados por trigger (U1 Python = 3)",
      next(h for h in u1["habilidades"] if h["id"] == "H1")["nivel"] == 3)

print("2. Autenticación (fn_autenticar)")
r = post("/api/auth/login", {"login": "yael.amari", "password": "nexus123", "rol": "user"})
check("Login correcto", r.ok and r.json()["cuenta"]["id"] == "U1", r.text)
r = post("/api/auth/login", {"login": "yael.amari", "password": "mala"})
check("Contraseña incorrecta → 401", r.status_code == 401, r.text)
r = post("/api/auth/login", {"login": "caribedata", "password": "nexus123", "rol": "user"})
check("Cuenta de empresa en pestaña de profesional → 403", r.status_code == 403, r.text)
r = post("/api/auth/register", {"rol": "profesional", "nombre": "Prueba Demo", "username": "prueba.demo",
                                "password": "secreta1", "ubicacion": "Montería, Colombia"})
check("Registro de profesional (sp_registrar_cuenta)", r.ok and r.json()["usuario"]["ubicacion"] == "Montería, Colombia", r.text)
nuevo = r.json()["usuario"]["id"] if r.ok else None
r = post("/api/auth/register", {"rol": "profesional", "nombre": "Otro", "username": "prueba.demo", "password": "secreta1"})
check("Usuario duplicado → 400 con mensaje", r.status_code == 400 and "ya está registrado" in r.json()["error"], r.text)

print("3. CRUD de usuarios y empresas")
r = post("/api/usuarios", {"nombre": "Usuario Admin Test", "rol_profesional": "Tester", "empresa_id": "E1"})
check("POST /api/usuarios", r.status_code == 201, r.text)
uid = r.json().get("id")
r = put(f"/api/usuarios/{uid}", {"nombre": "Usuario Editado", "ubicacion": "Cali", "empresa_id": "E2"})
check("PUT /api/usuarios/<id>", r.ok, r.text)
perfil = get(f"/api/usuarios/{uid}").json()
check("GET /api/usuarios/<id> refleja cambios", perfil["nombre"] == "Usuario Editado" and perfil["empresa_id"] == "E2", perfil)
check("DELETE /api/usuarios/<id>", delete(f"/api/usuarios/{uid}").ok)
check("Usuario eliminado → 404", get(f"/api/usuarios/{uid}").status_code == 404)
r = post("/api/empresas", {"nombre": "Empresa Test SAS", "sector": "Pruebas", "ubicacion": "Bogotá / Remoto"})
check("POST /api/empresas", r.status_code == 201, r.text)
eid = r.json().get("id")
check("PUT /api/empresas/<id>", put(f"/api/empresas/{eid}", {"color": "#123456"}).ok)
check("DELETE /api/empresas/<id>", delete(f"/api/empresas/{eid}").ok)
check("GET /api/usuarios y /api/empresas", get("/api/usuarios").ok and get("/api/empresas").ok)

print("4. Proyectos y trigger de niveles")
r = post("/api/proyectos", {"titulo": "Proyecto de prueba", "categoria": "QA", "descripcion": "x",
                            "participantes_ids": ["U11"], "habilidades_ids": ["H9", "H4"], "creador_id": "U11"})
check("POST /api/proyectos (sp_crear_proyecto)", r.status_code == 201, r.text)
pid = r.json().get("id")
hab = {h["id"]: h["nivel"] for h in get("/api/usuarios/U11").json()["habilidades"]}
check("Trigger subió H9 de U11 a nivel 2", hab.get("H9") == 2, hab)
r = post(f"/api/proyectos/{pid}/participante", {"usuario_id": "U10", "rol": "Dev"})
check("POST participante devuelve niveles nuevos", r.status_code == 201 and r.json()["niveles"], r.text)
r = put(f"/api/proyectos/{pid}", {"titulo": "X", "participantes_ids": ["U11"], "habilidades_ids": ["H4"],
                                  "user_id": "U1", "user_role": "user"})
check("Editar proyecto ajeno → 400 (regla en sp_actualizar_proyecto)", r.status_code == 400, r.text)
r = put(f"/api/proyectos/{pid}", {"titulo": "Proyecto editado", "participantes_ids": ["U11"], "habilidades_ids": ["H4"],
                                  "user_id": "U11", "user_role": "user"})
check("Editar proyecto propio", r.ok, r.text)
hab10 = {h["id"]: h["nivel"] for h in get("/api/usuarios/U10").json()["habilidades"]}
check("Al salir del proyecto, U10 vuelve a H9 nivel 1", hab10.get("H9") == 1, hab10)
r = post("/api/proyectos", {"titulo": "Sin datos", "participantes_ids": [], "habilidades_ids": []})
check("Proyecto sin participantes → 400", r.status_code == 400, r.text)
check("DELETE /api/proyectos/<id>", delete(f"/api/proyectos/{pid}", {"user_id": "U11"}).ok)
r = post("/api/habilidades", {"nombre": "Kubernetes", "categoria": "DevOps & Cloud"})
check("POST /api/habilidades", r.status_code == 201, r.text)
r = post("/api/habilidades", {"nombre": "kubernetes"})
check("Habilidad duplicada (sin importar mayúsculas) → 409", r.status_code == 409, r.text)

print("5. Vacantes, postulación (trigger) y contratación (procedimiento)")
r = post("/api/ofertas", {"empresa_id": "E5", "titulo": "Analista SQL", "modalidad": "Remoto",
                          "salario": "$5.200.000 COP", "descripcion": "x", "habilidades_ids": ["H7", "H9"]})
check("POST /api/ofertas (sp_publicar_oferta)", r.status_code == 201, r.text)
oid = r.json()["id"]
check("Salario guardado como número", get(f"/api/ofertas/{oid}").json()["salario_texto"] == "$5.200.000 COP")
r = get("/api/recomendaciones/oferta/O6").json()["candidatos"]
check("Ranking O6: Santiago primero (v_candidatos_oferta)", r[0]["id"] == "U12" and r[0]["match_pct"] == 100, r[:2])
check("Contacto interno detectado (Laura en Caribe Data Labs)", "Laura Pérez" in r[0]["contactos_internos"])
r = post("/api/postular", {"usuario_id": "U9", "oferta_id": "O7"})
check("Postularse a su propia empresa → 400 (trigger)", r.status_code == 400 and "Ya trabajas" in r.json()["error"], r.text)
r = post("/api/postular", {"usuario_id": "U5", "oferta_id": "O6"})
check("Postulación válida", r.ok, r.text)
r = post("/api/contratar", {"usuario_id": "U12", "empresa_id": "E5", "oferta_id": "O6"})
check("Contratar (sp_contratar_candidato)", r.ok and r.json()["cargo"] == "Ingeniero de Datos PostgreSQL", r.text)
o6 = get("/api/ofertas/O6").json()
check("Vacante cerrada y contratado registrado", o6["activa"] is False and o6["contratado_id"] == "U12", o6)
r = post("/api/contratar", {"usuario_id": "U10", "empresa_id": "E5", "oferta_id": "O6"})
check("Contratar en vacante cerrada → 400", r.status_code == 400 and "cerrada" in r.json()["error"], r.text)
r = post("/api/postular", {"usuario_id": "U1", "oferta_id": "O6"})
check("Postularse a vacante cerrada → 400 (trigger)", r.status_code == 400, r.text)
aud = get("/api/auditoria?limit=10").json()["registros"]
check("Auditoría registró la contratación con actor E5",
      any(a["tabla"] == "empleo" and a["operacion"] == "INSERT" and a["actor"] == "E5" for a in aud), aud[:3])
check("DELETE /api/postular", delete("/api/postular", {"usuario_id": "U5", "oferta_id": "O6"}).ok)
check("PUT /api/ofertas/<id>", put(f"/api/ofertas/{oid}", {"activa": False}).ok)
check("DELETE /api/ofertas/<id>", delete(f"/api/ofertas/{oid}").ok)
check("GET /api/ofertas", get("/api/ofertas").ok and get("/api/ofertas/O1/candidatos").ok)

print("6. Recomendaciones, búsqueda y talento")
rec = get("/api/recomendaciones/usuario/U10").json()
check("Vacantes recomendadas con % de match", rec["ofertas_recomendadas"] and "match_pct" in rec["ofertas_recomendadas"][0])
check("Contactos recomendados", isinstance(rec["contactos_recomendados"], list))
r = get("/api/search", params={"q": "bogota"}).json()
check("Búsqueda sin tildes encuentra 'Bogotá'", len(r["usuarios"]) >= 3, r)
check("GET /api/talento/top", get("/api/talento/top", params={"habilidad_id": "H1"}).json()["ranking"])

print("7. Grafo (PostgreSQL / Neo4j)")
r = get("/api/graph/shortest-path", params={"from_id": "U10", "to_id": "E4"}).json()
check("Ruta más corta U10 → E4", r["encontrado"] and r["saltos"] >= 1, r)
r = get("/api/usuarios/U12/camino-conexion", params={"otro_id": "U8"}).json()
check("Grados de separación U12 → U8", r["grado"] == 3, r)
check("Comparar usuarios", "habilidades_comunes" in get("/api/graph/comparar", params={"u1": "U1", "u2": "U2"}).json())
check("Usuarios cerca", "usuarios_cerca" in get("/api/usuarios/U1/cerca").json())
check("Estado del grafo", get("/api/graph/estado").ok)

print("8. Red social")
r = post("/api/conexiones/solicitar", {"de_id": "U3", "para_id": "U12"})
check("Solicitar conexión", r.status_code == 201, r.text)
r = post("/api/conexiones/solicitar", {"de_id": "U12", "para_id": "U3"})
check("Solicitud duplicada en sentido contrario → 400", r.status_code == 400, r.text)
check("Ver solicitudes", get("/api/conexiones/solicitudes", params={"user_id": "U12"}).json()["recibidas"])
check("Aceptar (sp_aceptar_conexion)", post("/api/conexiones/aceptar", {"user_id": "U12", "solicitante_id": "U3"}).ok)
r = post("/api/mensajes/enviar", {"de_id": "U12", "para_id": "U3", "contenido": "¡Gracias por conectar!"})
check("Mensaje entre conectados es 'directo' (trigger)", r.ok and r.json()["tipo"] == "directo", r.text)
r = post("/api/mensajes/enviar", {"de_id": "U12", "para_id": "U2", "contenido": "Hola"})
check("Mensaje a no conectado es 'solicitud' (trigger)", r.ok and r.json()["tipo"] == "solicitud", r.text)
check("Conversaciones", get("/api/mensajes/conversaciones", params={"user_id": "U12"}).json()["conversaciones"])
check("Chat", get("/api/mensajes/chat/U3", params={"user_id": "U12"}).json()["mensajes"])
r = post("/api/posts", {"usuario_id": "U12", "contenido": "Probando el feed", "habilidades_ids": ["H9"]})
check("Crear publicación", r.status_code == 201, r.text)
pub = r.json()["id"]
check("Like", post(f"/api/posts/{pub}/like", {"usuario_id": "U1"}).json()["liked"] is True)
check("Comentario", post(f"/api/posts/{pub}/comentarios", {"usuario_id": "U1", "contenido": "¡Bien!"}).status_code == 201)
check("Feed paginado", get("/api/posts", params={"page": 1, "limit": 2}).json()["has_more"] is True)
check("Evidencias", post("/api/usuarios/U12/evidencias", {"titulo": "Demo", "habilidad_id": "H9"}).status_code == 201)
check("Habilidad manual", post("/api/usuarios/U12/habilidades", {"habilidad_id": "H4"}).ok)

print("9. CV adaptado (sin Gemini usa plantilla)")
r = post("/api/ofertas/O7/optimizar-cv", {"usuario_id": "U10"})
check("Genera PDF", r.ok and get(r.json()["cv_url"]).headers.get("Content-Type", "").startswith("application/pdf"), r.text)

print("10. Inventario de objetos en la BD")
obj = get("/api/bd/objetos").json()
check("≥6 tablas, ≥2 funciones, ≥2 procedimientos, ≥2 vistas, ≥2 triggers",
      len(obj["tablas"]) >= 6 and len(obj["funciones"]) >= 2 and len(obj["procedimientos"]) >= 2
      and len(obj["vistas"]) >= 2 and len(obj["triggers"]) >= 2,
      {k: len(v) for k, v in obj.items()})
check("Ruta inexistente → 404 JSON", get("/api/no-existe").status_code == 404)

post("/api/seed")
print(f"\nResultado: {'TODO OK' if fallos == 0 else f'{fallos} fallo(s)'}")
sys.exit(1 if fallos else 0)
