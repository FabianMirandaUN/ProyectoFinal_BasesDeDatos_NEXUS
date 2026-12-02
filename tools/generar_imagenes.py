"""Genera las imágenes locales de la demo (avatares, logos e ilustraciones).
Así la app no depende de servicios externos (randomuser, unsplash, dicebear)."""
import math, os, random
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE = os.path.join(os.path.dirname(__file__), "..", "app", "src", "static", "img")
INK = (5, 5, 7)
FB = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
FM = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"

def font(path, size):
    try: return ImageFont.truetype(path, size)
    except OSError: return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)

def hexrgb(h): h = h.lstrip('#'); return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def avatar(path, iniciales, fondo, acento, seed):
    S = 400; rnd = random.Random(seed)
    im = Image.new("RGB", (S, S), fondo); d = ImageDraw.Draw(im)
    # aros decorativos al fondo (estilo neo-craft de la interfaz)
    r = rnd.randint(150, 200); x = rnd.choice([0, S]); y = rnd.choice([0, S])
    d.ellipse([x - r, y - r, x + r, y + r], outline=acento, width=22)
    f = font(FB, 168); w = d.textlength(iniciales, font=f)
    bbox = d.textbbox((0, 0), iniciales, font=f)
    d.text(((S - w) / 2, (S - (bbox[3] - bbox[1])) / 2 - bbox[1]), iniciales, font=f, fill=INK)
    im.save(path, optimize=True)

def logo(path, texto, color):
    S = 400; c = hexrgb(color)
    im = Image.new("RGB", (S, S), (247, 243, 238)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([40, 40, S - 40, S - 40], radius=70, fill=c, outline=INK, width=12)
    d.rounded_rectangle([40, 40, S - 40, S - 40], radius=70, outline=INK, width=12)
    f = font(FB, 150); w = d.textlength(texto, font=f)
    d.text(((S - w) / 2, 112), texto, font=f, fill=(255, 255, 255), stroke_width=4, stroke_fill=INK)
    im.save(path, optimize=True)

def ilustracion(path, titulo, c1, c2, seed, estilo):
    W, H = 1200, 675; rnd = random.Random(seed)
    im = Image.new("RGB", (W, H), c1); d = ImageDraw.Draw(im)
    for y in range(H):  # degradado vertical
        t = y / H; d.line([(0, y), (W, y)], fill=tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)))
    if estilo == "grafo":
        pts = [(rnd.randint(80, W - 80), rnd.randint(80, H - 160)) for _ in range(16)]
        for i, p in enumerate(pts):
            for q in sorted(pts, key=lambda q: math.dist(p, q))[1:4]:
                d.line([p, q], fill=(255, 255, 255), width=3)
        for p in pts:
            r = rnd.choice([14, 18, 24]); d.ellipse([p[0]-r, p[1]-r, p[0]+r, p[1]+r], fill=(142, 186, 255), outline=INK, width=5)
    elif estilo == "barras":
        for i in range(9):
            h = rnd.randint(120, 420); x = 140 + i * 105
            d.rounded_rectangle([x, H - 140 - h, x + 66, H - 140], radius=12, fill=(255, 255, 255), outline=INK, width=5)
        d.line([(100, H - 140), (W - 100, H - 140)], fill=INK, width=6)
    elif estilo == "tablas":
        for i in range(4):
            x = 110 + i * 260; y = 110 + (i % 2) * 120
            d.rounded_rectangle([x, y, x + 210, y + 250], radius=14, fill=(255, 255, 255), outline=INK, width=5)
            d.rectangle([x + 5, y + 5, x + 205, y + 50], fill=(142, 186, 255))
            for k in range(4): d.line([(x + 20, y + 80 + k * 40), (x + 190, y + 80 + k * 40)], fill=(150, 150, 160), width=4)
            if i < 3: d.line([(x + 210, y + 130), (x + 260, y + 130 + (120 if i % 2 == 0 else -120))], fill=INK, width=5)
    elif estilo == "nube":
        for i in range(3):
            x = 220 + i * 280; y = 170 + (i % 2) * 60
            d.rounded_rectangle([x, y, x + 200, y + 260], radius=20, fill=(255, 255, 255), outline=INK, width=6)
            for k in range(4): d.ellipse([x + 30, y + 30 + k * 55, x + 54, y + 54 + k * 55], fill=(52, 211, 153), outline=INK, width=3)
            for k in range(4): d.line([(x + 75, y + 42 + k * 55), (x + 170, y + 42 + k * 55)], fill=(120, 120, 130), width=6)
    f = font(FB, 52); fm = font(FM, 26)
    d.rounded_rectangle([60, H - 120, 60 + d.textlength(titulo, font=f) + 60, H - 40], radius=18, fill=(255, 255, 255), outline=INK, width=5)
    d.text((90, H - 112), titulo, font=f, fill=INK)
    d.text((W - 230, 40), "NexusPro", font=fm, fill=(255, 255, 255))
    im.save(path, optimize=True)

if __name__ == "__main__":
    os.makedirs(f"{BASE}/avatars", exist_ok=True); os.makedirs(f"{BASE}/logos", exist_ok=True); os.makedirs(f"{BASE}/seed", exist_ok=True)
    personas = {"U1": "Yael Amari", "U2": "Hannah Morales", "U3": "Carlos Mendoza", "U4": "Mateo Rivera",
                "U5": "Valentina Soto", "U6": "Alejandro Torres", "U7": "Sofía Vargas", "U8": "Daniel Herrera",
                "U9": "Laura Pérez", "U10": "Andrés Gómez", "U11": "Camila Ríos", "U12": "Santiago Núñez",
                "admin": "Admin Nexus", "default": "Nexus Pro"}
    fondos = ["#8EBAFF", "#FDE68A", "#A7F3D0", "#FBCFE8", "#C7D2FE", "#FED7AA", "#99F6E4", "#DDD6FE"]
    for i, (k, n) in enumerate(personas.items()):
        ini = "".join(p[0] for p in n.split()[:2]).upper()
        avatar(f"{BASE}/avatars/{k}.png", ini, hexrgb(fondos[i % len(fondos)]), hexrgb("#FFFFFF"), i)
    for k, (t, c) in {"E1": ("S&", "#2563eb"), "E2": ("BD", "#0d9488"), "E3": ("LA", "#7c3aed"),
                      "E4": ("NG", "#ea580c"), "E5": ("CD", "#0891b2")}.items():
        logo(f"{BASE}/logos/{k}.png", t, c)
    seeds = [("post1", "Consultas 40% más rápidas", (37, 99, 235), (30, 64, 175), "grafo"),
             ("post2", "Resiliencia en la nube", (13, 148, 136), (17, 94, 89), "nube"),
             ("post3", "Auditoría con triggers", (8, 145, 178), (21, 94, 117), "tablas"),
             ("evidencia1", "BD distribuida", (124, 58, 237), (76, 29, 149), "grafo"),
             ("evidencia2", "Sistema de diseño", (234, 88, 12), (154, 52, 18), "barras"),
             ("evidencia3", "Pipeline MLOps", (219, 39, 119), (131, 24, 67), "grafo"),
             ("evidencia4", "Modelo ER en 3FN", (22, 163, 74), (20, 83, 45), "tablas")]
    for i, (k, t, c1, c2, e) in enumerate(seeds):
        ilustracion(f"{BASE}/seed/{k}.png", t, c1, c2, i + 7, e)
    print("imagenes generadas")
