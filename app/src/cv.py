"""Hoja de vida adaptada a una vacante.

Si hay GEMINI_API_KEY se usa el modelo de Google para redactar el contenido;
si no, se arma una versión determinística con los datos de PostgreSQL, así la
función sirve también sin conexión a internet (por ejemplo, en la sustentación).
"""
import os

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "uploads"))


def call_gemini(prompt: str) -> str:
    """Invoca la API de Gemini con jerarquía de modelos y manejo de fallos."""
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY no está configurada en las variables de entorno.")

    from google import genai
    client = genai.Client(api_key=GEMINI_API_KEY)

    # Jerarquía: gemini-2.5-flash primero, con respaldo en gemini-3.5-flash y gemini-3.5-flash-lite
    models_to_try = ["gemini-2.5-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]
    last_err = None
    for m in models_to_try:
        try:
            resp = client.models.generate_content(
                model=m,
                contents=prompt
            )
            if resp and resp.text:
                return resp.text.strip()
        except Exception as ex:
            last_err = ex
            continue

    raise last_err or RuntimeError("No se pudo obtener respuesta del modelo Gemini.")


def extract_text_from_pdf(pdf_rel_path: str) -> str:
    """Extrae el contenido de texto de un archivo PDF existente usando pypdf."""
    try:
        clean_path = pdf_rel_path.lstrip("/")
        if clean_path.startswith("static/uploads/"):
            clean_path = clean_path.replace("static/uploads/", "", 1)
        full_path = os.path.join(UPLOAD_FOLDER, clean_path)

        if not os.path.exists(full_path):
            return ""

        import pypdf
        reader = pypdf.PdfReader(full_path)
        extracted = []
        for p in reader.pages:
            txt = p.extract_text()
            if txt:
                extracted.append(txt)
        return "\n".join(extracted)
    except Exception as e:
        print("Error extrayendo texto del PDF:", e)
        return ""


def generate_styled_resume_pdf(output_path: str, candidate_info: dict, vacancy_info: dict, ai_data):
    """Genera un PDF limpio, humano, ATS-friendly y con estética profesional Neo-Craft usando ReportLab."""
    import json
    import re
    import html
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors

    # Parsear ai_data si es string a dict
    parsed = {}
    if isinstance(ai_data, dict):
        parsed = ai_data
    elif isinstance(ai_data, str):
        # Intentar parsear JSON
        try:
            # Buscar bloque JSON
            m = re.search(r'\{.*\}', ai_data, re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
            else:
                parsed = json.loads(ai_data)
        except Exception:
            parsed = {}

    doc = SimpleDocTemplate(
        output_path,
        pagesize=letter,
        rightMargin=45, leftMargin=45, topMargin=40, bottomMargin=40
    )
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#050507')
    )
    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=15,
        textColor=colors.HexColor('#2563eb'),
        spaceAfter=3
    )
    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#4b5563')
    )
    heading_style = ParagraphStyle(
        'SectionHeader',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=15,
        textColor=colors.HexColor('#050507'),
        spaceBefore=10,
        spaceAfter=4
    )
    body_style = ParagraphStyle(
        'BodyDark',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor('#1f2937'),
        spaceAfter=4
    )
    bullet_style = ParagraphStyle(
        'BulletItem',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13.5,
        textColor=colors.HexColor('#2b2f38'),
        leftIndent=15,
        firstLineIndent=-10,
        spaceAfter=3
    )
    project_title_style = ParagraphStyle(
        'ProjectTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#0f172a'),
        spaceBefore=5,
        spaceAfter=2
    )

    story = []

    # Encabezado Ejecutivo Limpio
    story.append(Paragraph(html.escape(candidate_info.get("nombre", "Profesional NexusPro")), title_style))
    titular = parsed.get("titular_profesional") or candidate_info.get("rol_profesional", "Especialista")
    story.append(Paragraph(html.escape(titular), subtitle_style))

    contact_parts = []
    if candidate_info.get("email"):
        contact_parts.append(f"Email: {candidate_info['email']}")
    if candidate_info.get("ubicacion"):
        contact_parts.append(f"Ubicación: {candidate_info['ubicacion']}")
    contact_parts.append(f"Candidatura: {vacancy_info.get('titulo', 'Vacante')} en {vacancy_info.get('empresa', 'Empresa')}")
    story.append(Paragraph(" | ".join(contact_parts), meta_style))
    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#050507'), spaceAfter=8))

    if parsed and isinstance(parsed, dict) and "perfil_ejecutivo" in parsed:
        # 1. Perfil Ejecutivo
        perfil = parsed.get("perfil_ejecutivo")
        if perfil:
            perfil = str(perfil).replace('**', '').replace('"', '').replace('`', '').strip()
            story.append(Paragraph("RESUMEN PROFESIONAL", heading_style))
            story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cbd5e1'), spaceAfter=5))
            story.append(Paragraph(html.escape(perfil), body_style))

        # 2. Habilidades Priorizadas
        skills = parsed.get("habilidades_priorizadas", [])
        if skills:
            story.append(Paragraph("COMPETENCIAS CLAVE Y TECNOLOGÍAS", heading_style))
            story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cbd5e1'), spaceAfter=5))
            clean_skills = [re.sub(r'^[•\-\*]\s*', '', str(s)).replace('**', '').replace('"', '').replace('`', '').strip() for s in skills]
            story.append(Paragraph(" • ".join(html.escape(s) for s in clean_skills), body_style))

        # 3. Experiencia y Proyectos
        projs = parsed.get("experiencia_y_proyectos_destacados", [])
        if projs:
            story.append(Paragraph("EXPERIENCIA Y PROYECTOS DESTACADOS", heading_style))
            story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cbd5e1'), spaceAfter=5))
            for p in projs:
                p_title = str(p.get("titulo", "")).replace('**', '').replace('"', '').strip()
                p_rol = str(p.get("rol_o_empresa", "")).replace('**', '').replace('"', '').strip()
                header = f"<b>{html.escape(p_title)}</b>" + (f" &mdash; <i>{html.escape(p_rol)}</i>" if p_rol else "")
                story.append(Paragraph(header, project_title_style))
                for logro in p.get("logros", []):
                    clean_logro = re.sub(r'^[•\-\*]\s*', '', str(logro)).replace('**', '').replace('"', '').replace('`', '').strip()
                    story.append(Paragraph(f"&bull;&nbsp; {html.escape(clean_logro)}", bullet_style))
                story.append(Spacer(1, 2))

        # 4. Educación y Certificaciones
        edu = parsed.get("educacion_y_certificaciones", [])
        if edu:
            story.append(Paragraph("EDUCACIÓN Y CERTIFICACIONES", heading_style))
            story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cbd5e1'), spaceAfter=5))
            for e in edu:
                clean_e = re.sub(r'^[•\-\*]\s*', '', str(e)).replace('**', '').replace('"', '').replace('`', '').strip()
                story.append(Paragraph(f"&bull;&nbsp; {html.escape(clean_e)}", bullet_style))
    else:
        # Fallback limpio sin asteriscos ni comillas raras
        paragraphs = [p.strip() for p in str(ai_data).split("\n\n") if p.strip()]
        for p in paragraphs:
            p_clean = p.replace('**', '').replace('"', '').strip()
            if p_clean.startswith("#") or p_clean.isupper() and len(p_clean) < 50:
                clean_h = re.sub(r'^[#\s]+', '', p_clean)
                story.append(Paragraph(html.escape(clean_h), heading_style))
                story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor('#cbd5e1'), spaceAfter=5))
            else:
                lines = []
                for line in p_clean.splitlines():
                    line_s = line.strip()
                    if line_s.startswith(('- ', '* ', '• ')):
                        c_item = re.sub(r'^[-*•]\s*', '', line_s)
                        lines.append(f"&bull;&nbsp; {html.escape(c_item)}")
                    else:
                        lines.append(html.escape(line_s))
                story.append(Paragraph("<br/>".join(lines), body_style))
                story.append(Spacer(1, 3))

    doc.build(story)
    return True


def contenido_sin_ia(candidato: dict, oferta: dict) -> dict:
    """Arma el contenido del CV con los datos verificados de la base de datos."""
    requeridas = {r.lower() for r in oferta.get("requerimientos", [])}
    habilidades = candidato.get("habilidades", [])
    prioritarias = [h["nombre"] for h in habilidades if h["nombre"].lower() in requeridas]
    otras = [h["nombre"] for h in habilidades if h["nombre"].lower() not in requeridas]
    proyectos = []
    for p in candidato.get("proyectos", [])[:4]:
        logros = [f"{p['rol']} en un proyecto de {p['categoria'].lower()}."]
        if p.get("habilidades"):
            logros.append("Tecnologías aplicadas: " + ", ".join(p["habilidades"]) + ".")
        if p.get("descripcion"):
            logros.append(p["descripcion"])
        proyectos.append({"titulo": p["titulo"], "rol_o_empresa": p["rol"], "logros": logros})
    niveles = ", ".join(f"{h['nombre']} (nivel {h['nivel']})" for h in habilidades[:4])
    return {
        "titular_profesional": f"{candidato.get('rol_profesional', 'Profesional')} · candidato a {oferta['titulo']}",
        "perfil_ejecutivo": (
            f"{candidato.get('bio') or ''} Experiencia verificada en NexusPro: {niveles}. "
            f"Cumple {len(prioritarias)} de {len(requeridas) or 0} habilidades exigidas por {oferta['empresa']}."
        ).strip(),
        "habilidades_priorizadas": prioritarias + otras,
        "experiencia_y_proyectos_destacados": proyectos,
        "educacion_y_certificaciones": ["Información académica según hoja de vida original."],
    }
