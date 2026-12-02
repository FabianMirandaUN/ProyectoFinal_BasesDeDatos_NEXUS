"""Capturas complementarias: panel de BD tras la contratación y respuestas recortadas de Swagger."""
import asyncio, json, os, urllib.request
from playwright.async_api import async_playwright
BASE = "http://localhost:8000"; OUT = os.path.join(os.path.dirname(__file__), "..", "capturas")

def api(path, data=None, actor=None):
    h = {"Content-Type": "application/json"}
    if actor: h["X-Actor"] = actor
    req = urllib.request.Request(BASE + path, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None, headers=h)
    return json.loads(urllib.request.urlopen(req).read())

async def resp(sw, metodo, ruta, nombre, cuerpo=None, params=None):
    bloque = sw.locator(f".opblock-{metodo}:has(.opblock-summary-path[data-path='{ruta}'])").first
    await bloque.scroll_into_view_if_needed()
    await bloque.locator(".opblock-summary").first.click()
    await sw.wait_for_timeout(500)
    if cuerpo is not None:
        await bloque.locator("textarea.body-param__text").fill(json.dumps(cuerpo, ensure_ascii=False, indent=2))
    for k, v in (params or {}).items():
        await bloque.locator(f"tr[data-param-name='{k}'] input").fill(v)
    await bloque.locator("button.execute").click()
    await bloque.locator(".live-responses-table").wait_for()
    await sw.wait_for_timeout(600)
    # Cabecera de la operación + respuesta del servidor (sin el cuerpo de ejemplo)
    await bloque.locator(".opblock-summary").first.screenshot(path=f"{OUT}/{nombre}_op.png")
    await bloque.locator(".live-responses-table").first.screenshot(path=f"{OUT}/{nombre}_resp.png")
    await bloque.locator(".opblock-summary").first.click()
    print("✔", nombre)

async def main():
    api("/api/seed", {})
    api("/api/proyectos", {"titulo": "API de Inventarios Portuarios", "categoria": "Logística & Datos",
        "descripcion": "API REST con procedimientos almacenados y triggers de auditoría.",
        "participantes_ids": ["U12", "U11"], "habilidades_ids": ["H9", "H10"], "creador_id": "U12"}, actor="U12")
    api("/api/contratar", {"usuario_id": "U12", "empresa_id": "E5", "oferta_id": "O6"}, actor="E5")
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.25)
        pg = await ctx.new_page()
        await pg.goto(BASE + "/", wait_until="networkidle")
        await pg.click("#login-tab-admin"); await pg.click("button[type=submit]:has-text('Ingresar')")
        await pg.wait_for_timeout(2200)
        await pg.evaluate("document.getElementById('admin-sec-bd').scrollIntoView({block:'start'}); window.scrollBy(0,-20)")
        await pg.wait_for_timeout(700)
        await pg.screenshot(path=f"{OUT}/09_admin_bd_auditoria.png"); print("✔ 09")
        sw = await ctx.new_page()
        await sw.goto(BASE + "/docs", wait_until="networkidle"); await sw.wait_for_timeout(1200)
        await resp(sw, "get", "/api/salud", "s1_salud")
        await resp(sw, "post", "/api/auth/login", "s2_login", {"login": "santiago.nunez", "password": "nexus123", "rol": "user"})
        await resp(sw, "post", "/api/auth/login", "s3_login_error", {"login": "santiago.nunez", "password": "otra", "rol": "user"})
        await resp(sw, "get", "/api/ofertas/{id}/candidatos", "s4_candidatos", params={"id": "O6"})
        await resp(sw, "post", "/api/contratar", "s5_contratar_error", {"usuario_id": "U10", "empresa_id": "E5", "oferta_id": "O6"})
        await resp(sw, "post", "/api/postular", "s6_postular_error", {"usuario_id": "U5", "oferta_id": "O6"})
        await resp(sw, "get", "/api/auditoria", "s7_auditoria", params={"limit": "4"})
        await resp(sw, "get", "/api/graph/shortest-path", "s8_ruta", params={"from_id": "U10", "to_id": "E4"})
        await resp(sw, "post", "/api/proyectos", "s9_proyecto", {"titulo": "API de Inventarios", "categoria": "Logística",
                   "descripcion": "Creado desde Swagger", "creador_id": "U10", "participantes_ids": ["U10"], "habilidades_ids": ["H9", "H10"]})
        await resp(sw, "get", "/api/usuarios/{id}", "s10_perfil_andres", params={"id": "U10"})
        await b.close()
    api("/api/seed", {})
asyncio.run(main())
