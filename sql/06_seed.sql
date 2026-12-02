-- =============================================================================
-- 06_seed.sql — Datos de prueba representativos
-- La carga vive en un procedimiento para poder restaurar los datos de demo
-- desde la app (botón "Restaurar datos" del administrador) sin reiniciar Docker.
--
-- Contraseña de todas las cuentas de demo: nexus123   (admin: admin123)
-- Las contraseñas se guardan cifradas con bcrypt (pgcrypto).
--
-- Nota: los niveles de habilidad NO se insertan a mano: los calcula el trigger
-- trg_niveles_* al cargar participantes y habilidades de proyectos.
-- =============================================================================

CREATE OR REPLACE PROCEDURE sp_cargar_datos_demo()
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM set_config('app.actor', 'seed', true);

    -- ---------------------------------------------------------------- Ciudades
    INSERT INTO ciudad (id, nombre, pais) VALUES
        (1, 'Bogotá', 'Colombia'), (2, 'Medellín', 'Colombia'), (3, 'Cali', 'Colombia'),
        (4, 'Barranquilla', 'Colombia'), (5, 'Cartagena', 'Colombia'), (6, 'Bucaramanga', 'Colombia');
    PERFORM setval(pg_get_serial_sequence('ciudad', 'id'), 6);

    -- -------------------------------------------------------------- Habilidades
    INSERT INTO habilidad (id, nombre, categoria) VALUES
        ('H1',  'Python',                   'Backend & Data'),
        ('H2',  'Neo4j & Cypher',           'Bases de Datos'),
        ('H3',  'React & UI/UX',            'Frontend'),
        ('H4',  'Machine Learning',         'IA & Ciencia de Datos'),
        ('H5',  'Infraestructura Cloud',    'DevOps & Cloud'),
        ('H6',  'Arquitectura de Software', 'Ingeniería'),
        ('H7',  'SQL & NoSQL',              'Bases de Datos'),
        ('H8',  'Gestión Ágil (Scrum)',     'Liderazgo'),
        ('H9',  'PostgreSQL & PL/pgSQL',    'Bases de Datos'),
        ('H10', 'Docker & Contenedores',    'DevOps & Cloud');

    -- ------------------------------------------------------------------ Cuentas
    INSERT INTO cuenta (id, tipo, username, email, password_hash) VALUES
        ('ADMIN', 'admin',   'admin',            'admin@nexuspro.co',          crypt('admin123', gen_salt('bf', 8))),
        ('U1',  'usuario', 'yael.amari',        'yael.amari@nexus.dev',        crypt('nexus123', gen_salt('bf', 8))),
        ('U2',  'usuario', 'hannah.morales',    'hannah.morales@nexus.dev',    crypt('nexus123', gen_salt('bf', 8))),
        ('U3',  'usuario', 'carlos.mendoza',    'carlos.mendoza@nexus.dev',    crypt('nexus123', gen_salt('bf', 8))),
        ('U4',  'usuario', 'mateo.rivera',      'mateo.rivera@nexus.dev',      crypt('nexus123', gen_salt('bf', 8))),
        ('U5',  'usuario', 'valentina.soto',    'valentina.soto@nexus.dev',    crypt('nexus123', gen_salt('bf', 8))),
        ('U6',  'usuario', 'alejandro.torres',  'alejandro.torres@nexus.dev',  crypt('nexus123', gen_salt('bf', 8))),
        ('U7',  'usuario', 'sofia.vargas',      'sofia.vargas@nexus.dev',      crypt('nexus123', gen_salt('bf', 8))),
        ('U8',  'usuario', 'daniel.herrera',    'daniel.herrera@nexus.dev',    crypt('nexus123', gen_salt('bf', 8))),
        ('U9',  'usuario', 'laura.perez',       'laura.perez@nexus.dev',       crypt('nexus123', gen_salt('bf', 8))),
        ('U10', 'usuario', 'andres.gomez',      'andres.gomez@nexus.dev',      crypt('nexus123', gen_salt('bf', 8))),
        ('U11', 'usuario', 'camila.rios',       'camila.rios@nexus.dev',       crypt('nexus123', gen_salt('bf', 8))),
        ('U12', 'usuario', 'santiago.nunez',    'santiago.nunez@nexus.dev',    crypt('nexus123', gen_salt('bf', 8))),
        ('E1',  'empresa', 'salford',           'talento@salfordco.tech',      crypt('nexus123', gen_salt('bf', 8))),
        ('E2',  'empresa', 'borcelle',          'talento@borcelle.digital',    crypt('nexus123', gen_salt('bf', 8))),
        ('E3',  'empresa', 'lumine',            'talento@lumine.ai',           crypt('nexus123', gen_salt('bf', 8))),
        ('E4',  'empresa', 'novagraph',         'talento@novagraph.io',        crypt('nexus123', gen_salt('bf', 8))),
        ('E5',  'empresa', 'caribedata',        'talento@caribedata.co',       crypt('nexus123', gen_salt('bf', 8)));

    -- ----------------------------------------------------------------- Usuarios
    INSERT INTO usuario (id, nombre, rol_profesional, ciudad_id, bio, avatar_url) VALUES
        ('U1',  'Yael Amari',       'Full-Stack Software Engineer',  1, 'Desarrollo de software, arquitectura en la nube y diseño de interfaces modernas.', '/static/img/avatars/U1.png'),
        ('U2',  'Hannah Morales',   'Data Scientist & AI Lead',      2, 'Algoritmos de recomendación sobre grafos y modelos predictivos en Python.', '/static/img/avatars/U2.png'),
        ('U3',  'Carlos Mendoza',   'Cloud & DevOps Architect',      1, 'Infraestructura en la nube, automatización y despliegue de bases de datos.', '/static/img/avatars/U3.png'),
        ('U4',  'Mateo Rivera',     'Frontend Lead & UI Designer',   3, 'Experiencias interactivas, visualización de datos y sistemas de diseño.', '/static/img/avatars/U4.png'),
        ('U5',  'Valentina Soto',   'Backend & Database Specialist', 2, 'Modelado de datos híbrido SQL/NoSQL, optimización de consultas y APIs.', '/static/img/avatars/U5.png'),
        ('U6',  'Alejandro Torres', 'Product Manager & Agile Coach', 1, 'Líder de equipos multidisciplinarios en fintech y transformación digital.', '/static/img/avatars/U6.png'),
        ('U7',  'Sofía Vargas',     'Machine Learning Engineer',     4, 'Investigación en Graph Neural Networks y detección de anomalías.', '/static/img/avatars/U7.png'),
        ('U8',  'Daniel Herrera',   'Software Architect',            3, 'Arquitecto de microservicios distribuidos con 6 años en el sector.', '/static/img/avatars/U8.png'),
        ('U9',  'Laura Pérez',      'Data Engineer',                 4, 'Pipelines de datos, PostgreSQL y orquestación con contenedores.', '/static/img/avatars/U9.png'),
        ('U10', 'Andrés Gómez',     'Desarrollador Backend Junior',  5, 'Backend con Python y SQL; buscando su primer empleo formal.', '/static/img/avatars/U10.png'),
        ('U11', 'Camila Ríos',      'QA & Automation Engineer',      1, 'Pruebas automatizadas de APIs y aseguramiento de calidad.', '/static/img/avatars/U11.png'),
        ('U12', 'Santiago Núñez',   'Estudiante de Ing. de Sistemas', 4, 'Estudiante de Uninorte enfocado en bases de datos y desarrollo backend.', '/static/img/avatars/U12.png');

    -- ----------------------------------------------------------------- Empresas
    INSERT INTO empresa (id, nombre, sector, ciudad_id, modalidad_sede, descripcion, color, logo_url) VALUES
        ('E1', 'Salford & Co. Tech',    'Inteligencia Artificial & Cloud', 1, 'Remoto',     'Consultora de analítica avanzada, plataformas en la nube y motores de grafos.', '#2563eb', '/static/img/logos/E1.png'),
        ('E2', 'Borcelle Digital Labs', 'Fintech & Banca Digital',         2, 'Presencial', 'Innovación financiera y detección de fraude en tiempo real.',                    '#0d9488', '/static/img/logos/E2.png'),
        ('E3', 'Lumine AI Studio',      'EdTech & Producto Digital',       3, 'Híbrido',    'Plataformas educativas adaptativas con IA generativa.',                          '#7c3aed', '/static/img/logos/E3.png'),
        ('E4', 'NovaGraph Systems',     'Ciberseguridad & Datos',          4, 'Remoto',     'Análisis de redes complejas, trazabilidad y seguridad empresarial.',             '#ea580c', '/static/img/logos/E4.png'),
        ('E5', 'Caribe Data Labs',      'Logística & Analítica',           4, 'Híbrido',    'Datos y trazabilidad para la cadena logística del Caribe colombiano.',           '#0891b2', '/static/img/logos/E5.png');

    -- ------------------------------------------------------------------ Empleos
    INSERT INTO empleo (usuario_id, empresa_id, cargo, fecha_inicio) VALUES
        ('U1', 'E1', 'Graph Engineer',      '2024-02-01'),
        ('U2', 'E2', 'Lead Data Scientist', '2023-05-15'),
        ('U3', 'E1', 'Cloud Architect',     '2024-01-10'),
        ('U4', 'E3', 'UI/UX Lead',          '2025-03-01'),
        ('U5', 'E2', 'Database Specialist', '2024-07-01'),
        ('U6', 'E3', 'Product Manager',     '2023-09-01'),
        ('U7', 'E4', 'ML Engineer',         '2025-01-20'),
        ('U8', 'E4', 'Principal Architect', '2022-06-01'),
        ('U9', 'E5', 'Data Engineer',       '2025-04-01'),
        ('U11','E2', 'QA Automation Lead',  '2024-10-01');

    -- -------------------------------------------- Conexiones (el trigger ordena el par)
    INSERT INTO conexion (cuenta_a, cuenta_b, desde) VALUES
        ('U1','U2','2024-03-01'), ('U1','U3','2024-04-01'), ('U1','U4','2025-01-15'),
        ('U2','U5','2024-06-01'), ('U2','U7','2025-02-01'), ('U3','U5','2024-08-01'),
        ('U3','U8','2025-03-01'), ('U4','U6','2025-04-01'), ('U5','U7','2025-05-01'),
        ('U6','U8','2024-09-01'), ('U7','U8','2025-06-01'), ('U9','U7','2025-07-01'),
        ('U9','U2','2025-08-01'), ('U10','U5','2025-09-01'), ('U11','U6','2024-11-01'),
        ('U12','U9','2026-02-01'), ('U12','U4','2026-03-01');

    INSERT INTO solicitud_conexion (de_id, para_id, fecha, estado) VALUES
        ('U10', 'U1',  '2026-11-20 09:30', 'pendiente'),
        ('U11', 'U12', '2026-11-22 16:10', 'pendiente');

    -- ---------------------------------------------------------------- Proyectos
    INSERT INTO proyecto (id, titulo, descripcion, categoria, fecha_inicio, estado, creador_id) VALUES
        ('P1', 'Motor Antifraude en Tiempo Real', 'Detección de fraude financiero con análisis de redes y Python.', 'Fintech & Seguridad', '2026-03-01', 'Finalizado', 'U1'),
        ('P2', 'Plataforma E-Learning Adaptativa Lumine', 'Aplicación educativa con rutas de aprendizaje personalizadas.', 'EdTech & IA', '2026-06-01', 'En curso', 'U1'),
        ('P3', 'Clúster Cloud Automatizado para Bases NoSQL', 'Despliegue resiliente en la nube con monitoreo y respaldo automático.', 'Cloud & DevOps', '2026-08-01', 'En curso', 'U3'),
        ('P4', 'Recomendador Inteligente de Talento Humano', 'Emparejamiento entre candidatos y vacantes por afinidad de competencias.', 'HR Tech & IA', '2026-10-01', 'En curso', 'U2'),
        ('P5', 'Dashboard Analítico de Redes Corporativas', 'Visualizador interactivo de comunidades y liderazgo organizacional.', 'Visualización & UI', '2026-11-01', 'En curso', 'U4'),
        ('P6', 'Plataforma de Trazabilidad Logística', 'Seguimiento de contenedores en puerto con PostgreSQL, triggers y API REST en Docker.', 'Logística & Datos', '2026-09-01', 'En curso', 'U9'),
        ('P7', 'Sistema de Gestión Académica', 'Modelo relacional y API para inscripción de materias y notas.', 'EdTech', '2026-05-01', 'Finalizado', 'U12');

    -- Participantes y habilidades (aquí se disparan los triggers de niveles)
    INSERT INTO proyecto_participante (proyecto_id, usuario_id, rol, fecha_ingreso) VALUES
        ('P1','U1','Líder de Grafos','2026-03-01'), ('P1','U2','Científica de Datos','2026-03-01'), ('P1','U5','Especialista BD','2026-03-05'),
        ('P2','U1','Backend Graph Dev','2026-06-01'), ('P2','U4','Diseñador UI/UX','2026-06-01'), ('P2','U6','Scrum Master','2026-06-10'),
        ('P3','U3','DevOps Lead','2026-08-01'), ('P3','U5','DBA NoSQL','2026-08-01'), ('P3','U8','Arquitecto Cloud','2026-08-15'),
        ('P4','U1','Ingeniera Cypher','2026-10-01'), ('P4','U2','Investigadora IA','2026-10-01'), ('P4','U7','MLOps Engineer','2026-10-05'),
        ('P5','U4','Frontend Architect','2026-11-01'), ('P5','U3','Cloud Integrator','2026-11-01'), ('P5','U8','Tech Lead','2026-11-01'), ('P5','U6','Product Owner','2026-11-02'),
        ('P6','U9','Líder de Datos','2026-09-01'), ('P6','U12','Desarrollador Backend','2026-09-10'), ('P6','U10','Desarrollador SQL','2026-09-15'),
        ('P7','U12','Líder del proyecto','2026-05-01'), ('P7','U11','QA','2026-05-01'), ('P7','U4','Diseñador UI','2026-05-10');

    INSERT INTO proyecto_habilidad (proyecto_id, habilidad_id) VALUES
        ('P1','H1'), ('P1','H2'), ('P1','H5'), ('P1','H7'),
        ('P2','H1'), ('P2','H2'), ('P2','H3'), ('P2','H8'),
        ('P3','H5'), ('P3','H6'), ('P3','H7'), ('P3','H2'), ('P3','H10'),
        ('P4','H1'), ('P4','H2'), ('P4','H4'),
        ('P5','H3'), ('P5','H6'), ('P5','H5'), ('P5','H8'),
        ('P6','H9'), ('P6','H10'), ('P6','H1'), ('P6','H7'),
        ('P7','H9'), ('P7','H3'), ('P7','H8');

    -- Habilidades declaradas a mano en el perfil (nivel mínimo 1)
    INSERT INTO usuario_habilidad (usuario_id, habilidad_id, nivel, es_manual) VALUES
        ('U10', 'H10', 1, true), ('U11', 'H1', 1, true)
    ON CONFLICT (usuario_id, habilidad_id) DO UPDATE SET es_manual = true;

    -- ------------------------------------------------------------------ Ofertas
    INSERT INTO oferta (id, empresa_id, titulo, modalidad, salario, descripcion, fecha_publicacion) VALUES
        ('O1', 'E1', 'Ingeniero Senior de Grafos & Python', 'Remoto',           8500000, 'Especialista en Neo4j y Python para liderar el motor de recomendaciones.', '2026-10-25'),
        ('O2', 'E1', 'Arquitecto Cloud & DevOps',           'Híbrido - Bogotá',  9200000, 'Diseño y operación de infraestructura escalable para sistemas distribuidos.', '2026-10-28'),
        ('O3', 'E2', 'Líder de Ciencia de Datos & ML',      'Remoto',          10000000, 'Modelos predictivos y analítica de grafos sobre redes transaccionales.', '2026-10-30'),
        ('O4', 'E3', 'Desarrollador Full-Stack React & NoSQL','Híbrido - Cali', 6800000, 'Interfaces interactivas conectadas a bases de datos orientadas a grafos.', '2026-11-01'),
        ('O5', 'E4', 'Especialista en Seguridad de Redes',  'Remoto',           8900000, 'Análisis topológico de vulnerabilidades y trazabilidad de accesos.', '2026-11-02'),
        ('O6', 'E5', 'Ingeniero de Datos PostgreSQL',       'Híbrido - Barranquilla', 7800000, 'Modelos relacionales, procedimientos almacenados y pipelines de datos en contenedores.', '2026-11-15'),
        ('O7', 'E5', 'Desarrollador Backend Junior',        'Remoto',           4500000, 'APIs REST con Python y SQL para el equipo de trazabilidad.', '2026-11-18');

    INSERT INTO oferta_habilidad (oferta_id, habilidad_id, nivel_minimo) VALUES
        ('O1','H1',2), ('O1','H2',2), ('O1','H7',1),
        ('O2','H5',2), ('O2','H6',1), ('O2','H7',1),
        ('O3','H1',2), ('O3','H4',1), ('O3','H2',2),
        ('O4','H3',2), ('O4','H2',1), ('O4','H8',1),
        ('O5','H2',2), ('O5','H6',1), ('O5','H7',1),
        ('O6','H9',2), ('O6','H10',1), ('O6','H1',1),
        ('O7','H1',1), ('O7','H7',1), ('O7','H10',1);

    -- ------------------------------------------- Postulaciones (pasan por el trigger)
    INSERT INTO postulacion (usuario_id, oferta_id, fecha, estado, cv_aplicado_url, optimizado_ia) VALUES
        ('U1',  'O3', '2026-11-01', 'En revisión', '/static/uploads/resumes/default_cv.pdf', false),
        ('U2',  'O1', '2026-11-02', 'Destacada',   '/static/uploads/resumes/default_cv.pdf', true),
        ('U5',  'O1', '2026-11-02', 'En revisión', '/static/uploads/resumes/default_cv.pdf', false),
        ('U8',  'O4', '2026-11-03', 'En revisión', '/static/uploads/resumes/default_cv.pdf', false),
        ('U3',  'O5', '2026-11-03', 'Destacada',   '/static/uploads/resumes/default_cv.pdf', false),
        ('U12', 'O6', '2026-11-20', 'En revisión', '/static/uploads/resumes/default_cv.pdf', false),
        ('U10', 'O6', '2026-11-21', 'Destacada',   '/static/uploads/resumes/default_cv.pdf', false),
        ('U10', 'O7', '2026-11-21', 'En revisión', '/static/uploads/resumes/default_cv.pdf', false);

    -- -------------------------------------------------------------- Evidencias
    INSERT INTO evidencia (id, usuario_id, habilidad_id, titulo, descripcion, imagen_url, fecha) VALUES
        ('EV1', 'U1',  'H2', 'Arquitectura de Base de Datos Distribuida', 'Diagrama y métricas de latencia con replicación.', '/static/img/seed/evidencia1.png', '2026-10-15'),
        ('EV2', 'U4',  'H3', 'Sistema de Diseño Neo-Craft', 'Componentes accesibles en Tailwind CSS y Figma.', '/static/img/seed/evidencia2.png', '2026-10-20'),
        ('EV3', 'U2',  'H4', 'Pipeline MLOps con Graph Embeddings', 'Node2Vec en un pipeline continuo de detección de anomalías.', '/static/img/seed/evidencia3.png', '2026-10-28'),
        ('EV4', 'U12', 'H9', 'Modelo ER del Sistema Académico', 'Modelo relacional en 3FN con triggers de auditoría de notas.', '/static/img/seed/evidencia4.png', '2026-11-10');

    -- ----------------------------------------------------------- Publicaciones
    INSERT INTO publicacion (id, autor_id, contenido, imagen_url, fecha) VALUES
        ('PUB1', 'U1', '¡Hito cumplido! Optimizamos las consultas del motor antifraude en un 40% con índices y mejores estructuras de datos.', '/static/img/seed/post1.png', '2026-11-05 14:30'),
        ('PUB2', 'U3', 'Publicamos el reporte sobre arquitecturas distribuidas y resiliencia en la nube ante picos de tráfico.', '/static/img/seed/post2.png', '2026-11-06 09:15'),
        ('PUB3', 'U9', 'En Caribe Data Labs movimos la auditoría de contenedores a triggers de PostgreSQL: cero lógica duplicada en la API.', '/static/img/seed/post3.png', '2026-11-25 11:00');

    INSERT INTO publicacion_habilidad (publicacion_id, habilidad_id) VALUES
        ('PUB1','H2'), ('PUB1','H1'), ('PUB2','H5'), ('PUB2','H6'), ('PUB3','H9'), ('PUB3','H10');

    INSERT INTO reaccion (usuario_id, publicacion_id, fecha) VALUES
        ('U2','PUB1','2026-11-05 15:00'), ('U3','PUB1','2026-11-05 16:20'), ('U1','PUB2','2026-11-06 10:00'),
        ('U12','PUB3','2026-11-25 12:00'), ('U7','PUB3','2026-11-25 13:30');

    INSERT INTO comentario (id, publicacion_id, autor_id, contenido, fecha) VALUES
        ('COM1', 'PUB1', 'U2', '¡Excelente resultado! ¿Usaron índices compuestos?', '2026-11-05 15:10'),
        ('COM2', 'PUB3', 'U12', 'Justo lo que estamos aplicando en el proyecto final de Bases de Datos.', '2026-11-25 12:05');

    -- ---------------------------------------- Mensajes (el trigger define el tipo)
    INSERT INTO mensaje (id, de_id, para_id, contenido, fecha, leido) VALUES
        ('M1', 'U1', 'U2', 'Hola Hannah! ¿Cómo va el modelo de recomendación?', '2026-11-04 10:00', true),
        ('M2', 'U2', 'U1', '¡Hola Yael! Va excelente, logramos 94% de precisión evaluando centralidad.', '2026-11-04 10:05', true),
        ('M3', 'U4', 'U7', 'Hola Sofía, vi tus avances en GNN y me gustaría colaborar en la UI.', '2026-11-05 11:20', false),
        ('M4', 'U12', 'U9', 'Hola Laura, me postulé a la vacante de Ingeniero de Datos en Caribe Data Labs.', '2026-11-20 18:00', false);

    -- Las filas nuevas creadas desde la app empiezan en 100
    PERFORM setval('seq_usuario', 100, false);   PERFORM setval('seq_empresa', 100, false);
    PERFORM setval('seq_habilidad', 100, false); PERFORM setval('seq_proyecto', 100, false);
    PERFORM setval('seq_oferta', 100, false);    PERFORM setval('seq_mensaje', 100, false);
    PERFORM setval('seq_publicacion', 100, false); PERFORM setval('seq_comentario', 100, false);
    PERFORM setval('seq_evidencia', 100, false);
END;
$$;

-- Borra todos los datos y vuelve a cargar la demo (lo usa el botón del admin).
CREATE OR REPLACE PROCEDURE sp_restaurar_datos_demo()
LANGUAGE plpgsql
AS $$
BEGIN
    TRUNCATE auditoria, evidencia, reaccion, comentario, publicacion_habilidad, publicacion,
             mensaje, solicitud_conexion, conexion, empleo, postulacion, oferta_habilidad,
             oferta, usuario_habilidad, proyecto_habilidad, proyecto_participante, proyecto,
             empresa, usuario, cuenta, habilidad, ciudad
             RESTART IDENTITY CASCADE;
    CALL sp_cargar_datos_demo();
END;
$$;

CALL sp_cargar_datos_demo();
