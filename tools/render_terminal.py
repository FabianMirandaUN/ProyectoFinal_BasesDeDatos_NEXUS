"""Convierte salidas reales de psql (-a) en imágenes estilo terminal."""
import asyncio, glob, html, os, re, sys
from playwright.async_api import async_playwright

SRC = sys.argv[1] if len(sys.argv) > 1 else "/tmp/term"
OUT = os.path.join(os.path.dirname(__file__), "..", "capturas")

def colorear_sql(linea):
    esc = html.escape(linea)
    m = re.search(r"--.*$", esc)
    comentario = ""
    if m:
        comentario = f'<span class="cm">{m.group(0)}</span>'
        esc = esc[:m.start()]
    esc = re.sub(r"\b(SELECT|FROM|WHERE|ORDER BY|GROUP BY|JOIN|ON|AND|OR|CALL|BEGIN|ROLLBACK|INSERT INTO|VALUES|LIMIT|AS|CASE|WHEN|THEN|ELSE|END|DESC|ARRAY)\b",
                 r'<span class="kw">\1</span>', esc)
    esc = re.sub(r"('[^']*')", r'<span class="st">\1</span>', esc)
    return esc + comentario

def render(nombre):
    entrada = [l.rstrip("\n") for l in open(f"{SRC}/{nombre}.sql") if l.strip()]
    salida = [l.rstrip("\n") for l in open(f"{SRC}/{nombre}.txt")]
    filas, ptr, continua = [], 0, False
    for l in salida:
        if ptr < len(entrada) and l.strip() == entrada[ptr].strip() and l.strip():
            prompt = "nexus-#" if continua else "nexus=#"
            filas.append(f'<div class="in"><span class="pr">{prompt}</span> {colorear_sql(l)}</div>')
            sin_coment = re.sub(r"--.*$", "", l).strip()
            continua = not (sin_coment.endswith(";") or sin_coment.startswith("\\"))
            ptr += 1
        elif l.startswith("ERROR"):
            filas.append(f'<div class="err">{html.escape(l)}</div>')
        elif l.strip() in ("BEGIN", "ROLLBACK", "INSERT 0 1", "COMMIT"):
            filas.append(f'<div class="ok">{html.escape(l)}</div>')
        else:
            filas.append(f'<div class="out">{html.escape(l) or "&nbsp;"}</div>')
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    body{{margin:0;background:transparent}}
    .win{{display:inline-block;background:#0B1220;border-radius:12px;border:2px solid #050507;box-shadow:6px 6px 0 #050507;min-width:980px;overflow:hidden}}
    .bar{{background:#1F2937;padding:10px 14px;font:600 14px Inter,Arial;color:#CBD5E1;display:flex;gap:8px;align-items:center}}
    .d{{width:12px;height:12px;border-radius:50%;display:inline-block}}
    .body{{padding:14px 18px 16px;font:14.5px/1.42 'DejaVu Sans Mono',monospace;white-space:pre;color:#E2E8F0}}
    .in{{color:#F8FAFC}} .pr{{color:#8EBAFF;font-weight:700}} .kw{{color:#F472B6;font-weight:700}} .st{{color:#FDE68A}}
    .cm{{color:#94A3B8;font-style:italic}} .out{{color:#CBD5E1}} .err{{color:#FCA5A5;font-weight:700}} .ok{{color:#86EFAC}}
    </style></head><body><div class="win"><div class="bar"><span class="d" style="background:#F87171"></span>
    <span class="d" style="background:#FBBF24"></span><span class="d" style="background:#34D399"></span>
    <span style="margin-left:10px">psql · base de datos nexus (PostgreSQL 16)</span></div>
    <div class="body">{''.join(filas)}</div></div></body></html>"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=1.6)
        for f in sorted(glob.glob(f"{SRC}/t*.txt")):
            n = os.path.basename(f)[:-4]
            await pg.set_content(render(n))
            await pg.locator(".win").screenshot(path=f"{OUT}/{n}.png", omit_background=True)
            print("✔", n)
        await b.close()
asyncio.run(main())
