"""Recorre la app como en la sustentación y guarda capturas reales (Playwright + Chrome).
Uso: python tools/capturas.py  (con la app corriendo en http://localhost:8000)"""
import asyncio
import json
import os
import urllib.request

from playwright.async_api import async_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:8000")
OUT = os.path.join(os.path.dirname(__file__), "..", "capturas")
os.makedirs(OUT, exist_ok=True)


def api(path, data=None):
    req = urllib.request.Request(BASE + path, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())


async def shot(pg, nombre, full=False, el=None):
    await pg.wait_for_timeout(500)
    ruta = os.path.join(OUT, f"{nombre}.png")
    if el:
        await pg.locator(el).first.screenshot(path=ruta)
    else:
        await pg.screenshot(path=ruta, full_page=full)
    print("✔", nombre)


async def login(pg, tab, cuenta=None):
    await pg.evaluate("document.getElementById('app-main-container').classList.contains('hidden') || logoutSession()")
    await pg.wait_for_timeout(300)
    await pg.click(f"#login-tab-{tab}")
    if cuenta:
        await pg.select_option("#login-account-select", cuenta)
    await pg.wait_for_timeout(200)
    await pg.click("button[type=submit]:has-text('Ingresar')")
    await pg.wait_for_timeout(1600)


async def swagger(pg, metodo, ruta, nombre, cuerpo=None, params=None):
    bloque = pg.locator(f".opblock-{metodo}:has(.opblock-summary-path[data-path='{ruta}'])").first
    await bloque.scroll_into_view_if_needed()
    await bloque.locator(".opblock-summary").first.click()
    await pg.wait_for_timeout(500)
    tryit = bloque.locator("button.try-out__btn")
    if await tryit.count() and "Cancel" not in (await tryit.first.inner_text()):
        await tryit.first.click()
    if cuerpo is not None:
        await bloque.locator("textarea.body-param__text").fill(json.dumps(cuerpo, ensure_ascii=False, indent=2))
    for k, v in (params or {}).items():
        await bloque.locator(f"tr[data-param-name='{k}'] input").fill(v)
    await bloque.locator("button.execute").click()
    await bloque.locator(".live-responses-table").wait_for()
    await pg.wait_for_timeout(700)
    await bloque.locator(".live-responses-table").scroll_into_view_if_needed()
    await bloque.screenshot(path=os.path.join(OUT, f"{nombre}.png"))
    print("✔", nombre)


async def main():
    api("/api/seed", {})
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.25)
        pg = await ctx.new_page()
        pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await pg.goto(BASE + "/", wait_until="networkidle")
        await pg.wait_for_timeout(800)

        # --- Pantalla de inicio de sesión
        await shot(pg, "01_login")
        await pg.click("#login-tab-company")
        await pg.select_option("#login-account-select", "E5")
        await shot(pg, "02_login_empresa")

        # --- Registro
        await pg.click("#auth-mode-register")
        await pg.fill("#reg-nombre", "Isabella Martínez")
        await pg.fill("#reg-username", "isabella.martinez")
        await pg.fill("#reg-password", "nexus123")
        for sel, val in (("#reg-email", "isabella.martinez@nexus.dev"), ("#reg-rol", "Analista de Datos"),
                         ("#reg-ubicacion", "Barranquilla, Colombia")):
            if await pg.locator(sel).count():
                await pg.fill(sel, val)
        await shot(pg, "21_registro")
        await pg.click("#auth-mode-login")

        # --- Santiago: espacio, publicar proyecto y trigger de niveles
        await login(pg, "user", "U12")
        await shot(pg, "03_santiago_espacio")
        await pg.fill("#proj-title", "API de Inventarios Portuarios")
        await pg.fill("#proj-category", "Logística & Datos")
        await pg.fill("#proj-desc", "API REST con procedimientos almacenados y triggers de auditoría.")
        for uid in ("U11",):
            await pg.check(f"input[name='proj-part'][value='{uid}']")
        for hid in ("H9", "H10"):
            await pg.check(f"input[name='proj-skill'][value='{hid}']")
        await pg.locator("#proj-title").scroll_into_view_if_needed()
        await pg.evaluate("window.scrollBy(0, -120)")
        await shot(pg, "04_publicar_proyecto")
        await pg.click("button:has-text('Publicar Proyecto')")
        await pg.wait_for_timeout(1800)
        await pg.evaluate("window.scrollTo(0, 0)")
        await shot(pg, "05_santiago_nivel_subio")

        # --- Mensajes, solicitudes y feed (Santiago)
        await pg.evaluate("openSection('mensajes')")
        await pg.wait_for_timeout(1000)
        await pg.evaluate("openDMChatWith('U9')")
        await pg.wait_for_timeout(1200)
        await shot(pg, "18_mensajes")
        await pg.evaluate("openSection('solicitudes')")
        await pg.wait_for_timeout(1000)
        await shot(pg, "19_solicitudes")
        await pg.evaluate("openSection('feed')")
        await pg.wait_for_timeout(1400)
        await shot(pg, "20_feed")

        # --- Andrés: vacantes recomendadas
        await login(pg, "user", "U10")
        await pg.evaluate("openUserSubsection('vacantes')")
        await pg.wait_for_timeout(1400)
        await shot(pg, "17_andres_vacantes")

        # --- Empresa: ranking de candidatos y contratación
        await login(pg, "company", "E5")
        await pg.select_option("#company-offer-select", "O6")
        await pg.wait_for_timeout(1200)
        await pg.locator("#company-candidates-list").scroll_into_view_if_needed()
        await pg.evaluate("window.scrollBy(0, -260)")
        await shot(pg, "06_empresa_candidatos")
        await pg.evaluate("openFullUserProfile('U12', 'O6')")
        await pg.wait_for_timeout(1200)
        await pg.evaluate("window.scrollTo(0, 0)")
        await shot(pg, "07_perfil_contratar")
        await pg.click("button:has-text('Contratar Candidato')")
        await pg.wait_for_timeout(1800)
        await pg.evaluate("window.scrollTo(0, 0)")
        await shot(pg, "08_contratado")

        # --- Administrador
        await login(pg, "admin")
        await pg.wait_for_timeout(1500)
        await pg.select_option("#path-from-select", "U10")
        await pg.select_option("#path-to-select", "E4")
        await pg.evaluate("calculateAndDrawShortestPath()")
        await pg.wait_for_timeout(2500)
        await pg.locator("#admin-sec-graph").scroll_into_view_if_needed()
        await pg.evaluate("document.getElementById('admin-sec-graph').scrollIntoView({block:'start'}); window.scrollBy(0,-20)")
        await shot(pg, "10_admin_explorador_ruta")
        await pg.evaluate("document.getElementById('admin-sec-crud').scrollIntoView({block:'start'}); window.scrollBy(0,-20)")
        await shot(pg, "11_admin_usuarios")
        await pg.evaluate("document.getElementById('admin-sec-analytics').scrollIntoView({block:'start'}); window.scrollBy(0,-20)")
        await shot(pg, "12_admin_analitica")
        await pg.evaluate("renderAdminDbPanel()")
        await pg.wait_for_timeout(900)
        await pg.evaluate("document.getElementById('admin-sec-bd').scrollIntoView({block:'start'}); window.scrollBy(0,-20)")
        await shot(pg, "09_admin_bd_auditoria")

        # --- Swagger (/docs)
        sw = await ctx.new_page()
        await sw.goto(BASE + "/docs", wait_until="networkidle")
        await sw.wait_for_timeout(1500)
        await shot(sw, "13_swagger_inicio")
        await swagger(sw, "get", "/api/salud", "14a_swagger_salud")
        await swagger(sw, "get", "/api/ofertas/{id}/candidatos", "14_swagger_candidatos", params={"id": "O6"})
        await swagger(sw, "post", "/api/contratar", "15_swagger_error_contratar",
                      cuerpo={"usuario_id": "U10", "empresa_id": "E5", "oferta_id": "O6"})
        await swagger(sw, "post", "/api/postular", "16_swagger_error_postular",
                      cuerpo={"usuario_id": "U5", "oferta_id": "O6"})
        await swagger(sw, "get", "/api/auditoria", "16b_swagger_auditoria", params={"limit": "4"})
        await b.close()
    api("/api/seed", {})


asyncio.run(main())
