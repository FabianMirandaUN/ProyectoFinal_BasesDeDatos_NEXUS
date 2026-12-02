"""Genera el diagrama ER (desde information_schema) y el de arquitectura con Graphviz.
Uso: python tools/generar_diagramas.py   (requiere la BD corriendo y 'dot' instalado)"""
import os, subprocess, sys
import psycopg

OUT = os.path.join(os.path.dirname(__file__), "..", "docs")
DSN = os.environ.get("DSN", "host=/tmp dbname=nexus user=nexus")

GRUPOS = {
    "Cuentas": (["cuenta", "usuario", "empresa", "ciudad"], "#DBEAFE"),
    "Proyectos": (["proyecto", "proyecto_participante", "proyecto_habilidad", "habilidad", "usuario_habilidad"], "#DCFCE7"),
    "Empleo": (["oferta", "oferta_habilidad", "postulacion", "empleo", "auditoria"], "#FEF3C7"),
    "Red social": (["conexion", "solicitud_conexion", "mensaje", "publicacion", "publicacion_habilidad",
                    "comentario", "reaccion", "evidencia"], "#FCE7F3"),
}

def tipo_corto(t, n):
    t = {"character varying": "varchar", "timestamp with time zone": "timestamptz",
         "timestamp without time zone": "timestamp", "boolean": "bool", "integer": "int",
         "smallint": "smallint", "bigint": "bigint", "numeric": "numeric", "character": "char"}.get(t, t)
    return f"{t}({n})" if n and t in ("varchar", "char") else t

with psycopg.connect(DSN) as c:
    cols = c.execute("""SELECT table_name, column_name, data_type, character_maximum_length
                          FROM information_schema.columns WHERE table_schema='public'
                           AND table_name IN (SELECT table_name FROM information_schema.tables
                                               WHERE table_schema='public' AND table_type='BASE TABLE')
                         ORDER BY table_name, ordinal_position""").fetchall()
    pks = {(r[0], r[1]) for r in c.execute("""SELECT tc.table_name, kcu.column_name FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu ON kcu.constraint_name = tc.constraint_name
           WHERE tc.constraint_type='PRIMARY KEY' AND tc.table_schema='public'""")}
    fks = c.execute("""SELECT cl.relname, a.attname, fcl.relname, con.conname
                         FROM pg_constraint con
                         JOIN pg_class cl ON cl.oid = con.conrelid JOIN pg_class fcl ON fcl.oid = con.confrelid
                         JOIN LATERAL unnest(con.conkey) WITH ORDINALITY k(attnum, ord) ON true
                         JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.attnum
                        WHERE con.contype='f' AND k.ord = 1""").fetchall()
fkcols = {(t, col) for t, col, _, _ in fks}
tablas = {}
for t, col, dt, n in cols:
    tablas.setdefault(t, []).append((col, tipo_corto(dt, n)))

def er(compacto: bool, nombre: str, rankdir: str = "LR", tipos: bool = True):
    g = ['digraph ER {', f'graph [rankdir={rankdir}, splines=true, nodesep=0.25, ranksep=0.9, fontname="Helvetica", pad=0.2, bgcolor="white"];',
         'node [shape=plain, fontname="Helvetica", fontsize=10];', 'edge [color="#475569", arrowhead=crow, arrowtail=tee, dir=both, penwidth=1.1];']
    for grupo, (ts, color) in GRUPOS.items():
        g.append(f'subgraph "cluster_{grupo}" {{ label="{grupo}"; fontsize=13; fontname="Helvetica-Bold"; style="rounded,filled"; color="#94A3B8"; fillcolor="{color}55";')
        for t in ts:
            filas = []
            for col, ty in tablas[t]:
                es_pk, es_fk = (t, col) in pks, (t, col) in fkcols
                if compacto and not (es_pk or es_fk) and len(tablas[t]) > 5 and col not in ("nombre", "titulo", "estado", "nivel", "tipo", "username"):
                    continue
                marca = ("PK " if es_pk else "") + ("FK " if es_fk else "")
                marca = f'<FONT POINT-SIZE="7" COLOR="#64748B">{marca}</FONT>' if marca else ""
                col_html = f"<B>{col}</B>" if es_pk else (f"<I>{col}</I>" if es_fk else col)
                tipo_html = f'<TD ALIGN="LEFT" BORDER="0"><FONT COLOR="#64748B" POINT-SIZE="9">{ty}</FONT></TD>' if tipos else ''
                filas.append(f'<TR><TD ALIGN="LEFT" BORDER="0">{marca}{col_html}</TD>{tipo_html}</TR>')
            if compacto:
                ocultas = len(tablas[t]) - len(filas)
                if ocultas > 0:
                    filas.append(f'<TR><TD COLSPAN="2" ALIGN="LEFT" BORDER="0"><FONT COLOR="#94A3B8" POINT-SIZE="8">+ {ocultas} atributos</FONT></TD></TR>')
            g.append(f'"{t}" [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="2" BGCOLOR="white" COLOR="#0F172A">'
                     f'<TR><TD COLSPAN="2" BGCOLOR="#0F172A"><FONT COLOR="white"><B> {t} </B></FONT></TD></TR>{"".join(filas)}</TABLE>>];')
        g.append('}')
    vistos = set()
    for t, col, ft, con in fks:
        if (t, ft, col) in vistos: continue
        vistos.add((t, ft, col))
        g.append(f'"{ft}" -> "{t}" [tooltip="{con}"];')
    g.append('}')
    dot = "\n".join(g)
    open(f"{OUT}/{nombre}.dot", "w").write(dot)
    subprocess.run(["dot", "-Tpng", "-Gdpi=170", f"{OUT}/{nombre}.dot", "-o", f"{OUT}/{nombre}.png"], check=True)
    subprocess.run(["dot", "-Tpdf", f"{OUT}/{nombre}.dot", "-o", f"{OUT}/{nombre}.pdf"], check=True)
    os.remove(f"{OUT}/{nombre}.dot")

er(False, "diagrama_er")
er(True, "diagrama_er_compacto")
er(True, "diagrama_er_informe", rankdir="TB", tipos=False)
print("ER listo:", len(tablas), "tablas,", len(fks), "FK")


def er_resumen(nombre: str = "diagrama_er_resumen"):
    """Diagrama para el informe: una caja por tabla (con su PK) y relaciones 1:N."""
    g = ['digraph ER {', 'graph [rankdir=LR, splines=true, nodesep=0.12, ranksep=0.55, fontname="Helvetica", pad=0.1, newrank=true];',
         'node [shape=plain, fontname="Helvetica", fontsize=15];',
         'edge [color="#475569", arrowhead=crow, arrowtail=tee, dir=both, penwidth=1.3];']
    for grupo, (ts, color) in GRUPOS.items():
        g.append(f'subgraph "cluster_{grupo}" {{ label="{grupo}"; fontsize=17; fontname="Helvetica-Bold"; style="rounded,filled"; color="#94A3B8"; fillcolor="{color}"; margin=8;')
        for t in ts:
            pk = ", ".join(c for c, _ in tablas[t] if (t, c) in pks)
            g.append(f'"{t}" [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="4" BGCOLOR="white" COLOR="#0F172A">'
                     f'<TR><TD BGCOLOR="#0F172A"><FONT COLOR="white"><B>{t}</B></FONT></TD></TR>'
                     f'<TR><TD><FONT POINT-SIZE="11" COLOR="#475569">PK: {pk}</FONT></TD></TR></TABLE>>];')
        g.append('}')
    vistos = set()
    for t, col, ft, con in fks:
        if (t, ft) in vistos: continue
        vistos.add((t, ft))
        g.append(f'"{ft}" -> "{t}";')
    g.append('}')
    open(f"{OUT}/{nombre}.dot", "w").write("\n".join(g))
    subprocess.run(["dot", "-Tpng", "-Gdpi=200", f"{OUT}/{nombre}.dot", "-o", f"{OUT}/{nombre}.png"], check=True)
    subprocess.run(["dot", "-Tpdf", f"{OUT}/{nombre}.dot", "-o", f"{OUT}/{nombre}.pdf"], check=True)
    os.remove(f"{OUT}/{nombre}.dot")


er_resumen()
