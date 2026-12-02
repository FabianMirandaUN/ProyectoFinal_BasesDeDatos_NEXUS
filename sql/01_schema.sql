-- =============================================================================
-- NexusPro · Proyecto Final de Bases de Datos (Uninorte)
-- 01_schema.sql — Extensiones, secuencias, tablas, restricciones e índices
-- Motor: PostgreSQL 16
--
-- Este archivo se ejecuta automáticamente la primera vez que arranca el
-- contenedor "db" (carpeta /docker-entrypoint-initdb.d, orden alfabético).
-- =============================================================================

-- pgcrypto: hash de contraseñas (crypt + bcrypt). unaccent: comparar sin tildes.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- -----------------------------------------------------------------------------
-- Función auxiliar de dominio (debe existir antes de los índices que la usan).
-- unaccent() no es IMMUTABLE, así que se envuelve en una función que sí lo es
-- para poder usarla en índices únicos ("Bogotá" y "bogota" son la misma ciudad).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_normalizar(p_texto TEXT)
RETURNS TEXT
LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
AS $$
    SELECT lower(trim(public.unaccent('public.unaccent'::regdictionary, p_texto)));
$$;

-- -----------------------------------------------------------------------------
-- Secuencias para los identificadores legibles (U101, E101, O101, ...).
-- Los datos de prueba usan ids fijos (U1..U12) y las nuevas filas empiezan en 100.
-- -----------------------------------------------------------------------------
CREATE SEQUENCE seq_usuario     START 100;
CREATE SEQUENCE seq_empresa     START 100;
CREATE SEQUENCE seq_habilidad   START 100;
CREATE SEQUENCE seq_proyecto    START 100;
CREATE SEQUENCE seq_oferta      START 100;
CREATE SEQUENCE seq_mensaje     START 100;
CREATE SEQUENCE seq_publicacion START 100;
CREATE SEQUENCE seq_comentario  START 100;
CREATE SEQUENCE seq_evidencia   START 100;

-- =============================================================================
-- 1. CATÁLOGOS
-- =============================================================================

-- Ciudad: elimina la dependencia transitiva ubicacion -> ciudad_normalizada
-- que existía en el modelo de grafo (3FN).
CREATE TABLE ciudad (
    id      SMALLSERIAL  PRIMARY KEY,
    nombre  VARCHAR(80)  NOT NULL,
    pais    VARCHAR(60)  NOT NULL DEFAULT 'Colombia'
);
CREATE UNIQUE INDEX ux_ciudad_nombre_pais ON ciudad (fn_normalizar(nombre), fn_normalizar(pais));

CREATE TABLE habilidad (
    id         VARCHAR(20)  PRIMARY KEY DEFAULT ('H' || nextval('seq_habilidad')),
    nombre     VARCHAR(80)  NOT NULL,
    categoria  VARCHAR(80)  NOT NULL DEFAULT 'General'
);
CREATE UNIQUE INDEX ux_habilidad_nombre ON habilidad (fn_normalizar(nombre));

-- =============================================================================
-- 2. CUENTAS (supertipo) Y SUS SUBTIPOS USUARIO / EMPRESA
-- Generalización exclusiva: cada cuenta es de un solo tipo. La FK compuesta
-- (id, tipo) garantiza que un "usuario" solo apunte a cuentas tipo 'usuario'.
-- =============================================================================
CREATE TABLE cuenta (
    id             VARCHAR(20)   PRIMARY KEY,
    tipo           VARCHAR(10)   NOT NULL CHECK (tipo IN ('usuario', 'empresa', 'admin')),
    username       VARCHAR(50)   NOT NULL UNIQUE CHECK (username = lower(username) AND username ~ '^[a-z0-9._-]{3,50}$'),
    email          VARCHAR(120)  UNIQUE CHECK (email IS NULL OR email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    password_hash  TEXT          NOT NULL,
    creada_en      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    UNIQUE (id, tipo)
);

CREATE TABLE usuario (
    id               VARCHAR(20)   PRIMARY KEY,
    tipo             VARCHAR(10)   NOT NULL DEFAULT 'usuario' CHECK (tipo = 'usuario'),
    nombre           VARCHAR(120)  NOT NULL,
    rol_profesional  VARCHAR(120)  NOT NULL DEFAULT 'Profesional en Tecnología',
    ciudad_id        SMALLINT      REFERENCES ciudad (id),
    bio              TEXT,
    avatar_url       TEXT,
    cv_url           TEXT          NOT NULL DEFAULT '/static/uploads/resumes/default_cv.pdf',
    FOREIGN KEY (id, tipo) REFERENCES cuenta (id, tipo) ON DELETE CASCADE
);

CREATE TABLE empresa (
    id              VARCHAR(20)   PRIMARY KEY,
    tipo            VARCHAR(10)   NOT NULL DEFAULT 'empresa' CHECK (tipo = 'empresa'),
    nombre          VARCHAR(120)  NOT NULL UNIQUE,
    sector          VARCHAR(120)  NOT NULL DEFAULT 'Tecnología',
    ciudad_id       SMALLINT      REFERENCES ciudad (id),
    modalidad_sede  VARCHAR(30)   CHECK (modalidad_sede IN ('Presencial', 'Híbrido', 'Remoto')),
    descripcion     TEXT,
    color           CHAR(7)       NOT NULL DEFAULT '#2563eb' CHECK (color ~ '^#[0-9A-Fa-f]{6}$'),
    logo_url        TEXT,
    FOREIGN KEY (id, tipo) REFERENCES cuenta (id, tipo) ON DELETE CASCADE
);

-- =============================================================================
-- 3. PROYECTOS Y HABILIDADES
-- =============================================================================
CREATE TABLE proyecto (
    id            VARCHAR(20)   PRIMARY KEY DEFAULT ('P' || nextval('seq_proyecto')),
    titulo        VARCHAR(150)  NOT NULL,
    descripcion   TEXT,
    categoria     VARCHAR(80)   NOT NULL DEFAULT 'Tecnología',
    fecha_inicio  DATE          NOT NULL DEFAULT CURRENT_DATE,
    estado        VARCHAR(20)   NOT NULL DEFAULT 'En curso' CHECK (estado IN ('En curso', 'Finalizado', 'Pausado')),
    creador_id    VARCHAR(20)   REFERENCES usuario (id) ON DELETE SET NULL
);

CREATE TABLE proyecto_participante (
    proyecto_id    VARCHAR(20)  NOT NULL REFERENCES proyecto (id) ON DELETE CASCADE,
    usuario_id     VARCHAR(20)  NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    rol            VARCHAR(80)  NOT NULL DEFAULT 'Colaborador',
    fecha_ingreso  DATE         NOT NULL DEFAULT CURRENT_DATE,
    PRIMARY KEY (proyecto_id, usuario_id)
);
CREATE INDEX ix_participante_usuario ON proyecto_participante (usuario_id);

CREATE TABLE proyecto_habilidad (
    proyecto_id   VARCHAR(20)  NOT NULL REFERENCES proyecto (id) ON DELETE CASCADE,
    habilidad_id  VARCHAR(20)  NOT NULL REFERENCES habilidad (id) ON DELETE CASCADE,
    PRIMARY KEY (proyecto_id, habilidad_id)
);
CREATE INDEX ix_proyecto_habilidad_hab ON proyecto_habilidad (habilidad_id);

-- Nivel de cada habilidad del usuario = número de proyectos donde la usó.
-- Lo mantiene el trigger trg_niveles_* (desnormalización controlada: evita
-- recalcular con JOINs en cada lectura del perfil).
CREATE TABLE usuario_habilidad (
    usuario_id      VARCHAR(20)  NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    habilidad_id    VARCHAR(20)  NOT NULL REFERENCES habilidad (id) ON DELETE CASCADE,
    nivel           SMALLINT     NOT NULL DEFAULT 1 CHECK (nivel >= 0),
    es_manual       BOOLEAN      NOT NULL DEFAULT false,
    actualizado_en  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (usuario_id, habilidad_id)
);
CREATE INDEX ix_usuario_habilidad_hab ON usuario_habilidad (habilidad_id);

-- =============================================================================
-- 4. OFERTAS, POSTULACIONES Y EMPLEO
-- =============================================================================
CREATE TABLE oferta (
    id                 VARCHAR(20)    PRIMARY KEY DEFAULT ('O' || nextval('seq_oferta')),
    empresa_id         VARCHAR(20)    NOT NULL REFERENCES empresa (id) ON DELETE CASCADE,
    titulo             VARCHAR(150)   NOT NULL,
    modalidad          VARCHAR(40)    NOT NULL DEFAULT 'Remoto',
    salario            NUMERIC(14,2)  CHECK (salario IS NULL OR salario >= 0),
    moneda             CHAR(3)        NOT NULL DEFAULT 'COP',
    descripcion        TEXT,
    activa             BOOLEAN        NOT NULL DEFAULT true,
    fecha_publicacion  DATE           NOT NULL DEFAULT CURRENT_DATE,
    fecha_cierre       DATE,
    CHECK (fecha_cierre IS NULL OR fecha_cierre >= fecha_publicacion)
);
CREATE INDEX ix_oferta_empresa ON oferta (empresa_id);

CREATE TABLE oferta_habilidad (
    oferta_id     VARCHAR(20)  NOT NULL REFERENCES oferta (id) ON DELETE CASCADE,
    habilidad_id  VARCHAR(20)  NOT NULL REFERENCES habilidad (id) ON DELETE CASCADE,
    nivel_minimo  SMALLINT     NOT NULL DEFAULT 1 CHECK (nivel_minimo BETWEEN 1 AND 10),
    PRIMARY KEY (oferta_id, habilidad_id)
);
CREATE INDEX ix_oferta_habilidad_hab ON oferta_habilidad (habilidad_id);

CREATE TABLE postulacion (
    usuario_id       VARCHAR(20)  NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    oferta_id        VARCHAR(20)  NOT NULL REFERENCES oferta (id) ON DELETE CASCADE,
    fecha            DATE         NOT NULL DEFAULT CURRENT_DATE,
    estado           VARCHAR(20)  NOT NULL DEFAULT 'En revisión'
                     CHECK (estado IN ('En revisión', 'Destacada', 'Contratado', 'No seleccionado')),
    cv_aplicado_url  TEXT,
    optimizado_ia    BOOLEAN      NOT NULL DEFAULT false,
    PRIMARY KEY (usuario_id, oferta_id)
);
CREATE INDEX ix_postulacion_oferta ON postulacion (oferta_id);

-- Historial laboral. El empleo vigente es el que tiene fecha_fin NULL.
CREATE TABLE empleo (
    id            SERIAL        PRIMARY KEY,
    usuario_id    VARCHAR(20)   NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    empresa_id    VARCHAR(20)   NOT NULL REFERENCES empresa (id) ON DELETE CASCADE,
    oferta_id     VARCHAR(20)   REFERENCES oferta (id) ON DELETE SET NULL,
    cargo         VARCHAR(120)  NOT NULL,
    fecha_inicio  DATE          NOT NULL DEFAULT CURRENT_DATE,
    fecha_fin     DATE,
    CHECK (fecha_fin IS NULL OR fecha_fin >= fecha_inicio)
);
-- Regla de negocio: una persona tiene como máximo un empleo vigente.
CREATE UNIQUE INDEX ux_empleo_vigente ON empleo (usuario_id) WHERE fecha_fin IS NULL;
CREATE INDEX ix_empleo_empresa ON empleo (empresa_id) WHERE fecha_fin IS NULL;

-- =============================================================================
-- 5. RED SOCIAL: CONEXIONES, SOLICITUDES Y MENSAJES
-- =============================================================================

-- Conexión no dirigida: se guarda una sola fila con cuenta_a < cuenta_b
-- (el trigger trg_conexion_normalizar ordena el par antes de insertar).
CREATE TABLE conexion (
    cuenta_a  VARCHAR(20)  NOT NULL REFERENCES cuenta (id) ON DELETE CASCADE,
    cuenta_b  VARCHAR(20)  NOT NULL REFERENCES cuenta (id) ON DELETE CASCADE,
    desde     DATE         NOT NULL DEFAULT CURRENT_DATE,
    PRIMARY KEY (cuenta_a, cuenta_b),
    CHECK (cuenta_a < cuenta_b)
);
CREATE INDEX ix_conexion_b ON conexion (cuenta_b);

CREATE TABLE solicitud_conexion (
    id       SERIAL       PRIMARY KEY,
    de_id    VARCHAR(20)  NOT NULL REFERENCES cuenta (id) ON DELETE CASCADE,
    para_id  VARCHAR(20)  NOT NULL REFERENCES cuenta (id) ON DELETE CASCADE,
    fecha    TIMESTAMP(0) NOT NULL DEFAULT now(),
    estado   VARCHAR(12)  NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente', 'aceptada', 'rechazada')),
    CHECK (de_id <> para_id)
);
-- Solo puede haber UNA solicitud pendiente por par, sin importar la dirección.
CREATE UNIQUE INDEX ux_solicitud_pendiente
    ON solicitud_conexion (LEAST(de_id, para_id), GREATEST(de_id, para_id))
    WHERE estado = 'pendiente';

CREATE TABLE mensaje (
    id         VARCHAR(20)   PRIMARY KEY DEFAULT ('M' || nextval('seq_mensaje')),
    de_id      VARCHAR(20)   NOT NULL REFERENCES cuenta (id) ON DELETE CASCADE,
    para_id    VARCHAR(20)   NOT NULL REFERENCES cuenta (id) ON DELETE CASCADE,
    contenido  TEXT          NOT NULL CHECK (length(trim(contenido)) > 0),
    fecha      TIMESTAMP(0)  NOT NULL DEFAULT now(),
    leido      BOOLEAN       NOT NULL DEFAULT false,
    tipo       VARCHAR(10)   NOT NULL DEFAULT 'solicitud' CHECK (tipo IN ('directo', 'solicitud')),
    CHECK (de_id <> para_id)
);
CREATE INDEX ix_mensaje_para ON mensaje (para_id, fecha DESC);
CREATE INDEX ix_mensaje_de ON mensaje (de_id, fecha DESC);

-- =============================================================================
-- 6. CONTENIDO: PUBLICACIONES, COMENTARIOS, REACCIONES Y EVIDENCIAS
-- =============================================================================
CREATE TABLE publicacion (
    id          VARCHAR(20)   PRIMARY KEY DEFAULT ('PUB' || nextval('seq_publicacion')),
    autor_id    VARCHAR(20)   NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    contenido   TEXT          NOT NULL CHECK (length(trim(contenido)) > 0),
    imagen_url  TEXT,
    fecha       TIMESTAMP(0)  NOT NULL DEFAULT now()
);
CREATE INDEX ix_publicacion_fecha ON publicacion (fecha DESC);

CREATE TABLE publicacion_habilidad (
    publicacion_id  VARCHAR(20)  NOT NULL REFERENCES publicacion (id) ON DELETE CASCADE,
    habilidad_id    VARCHAR(20)  NOT NULL REFERENCES habilidad (id) ON DELETE CASCADE,
    PRIMARY KEY (publicacion_id, habilidad_id)
);

CREATE TABLE comentario (
    id              VARCHAR(20)   PRIMARY KEY DEFAULT ('COM' || nextval('seq_comentario')),
    publicacion_id  VARCHAR(20)   NOT NULL REFERENCES publicacion (id) ON DELETE CASCADE,
    autor_id        VARCHAR(20)   NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    contenido       TEXT          NOT NULL CHECK (length(trim(contenido)) > 0),
    fecha           TIMESTAMP(0)  NOT NULL DEFAULT now()
);
CREATE INDEX ix_comentario_publicacion ON comentario (publicacion_id);

CREATE TABLE reaccion (
    usuario_id      VARCHAR(20)   NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    publicacion_id  VARCHAR(20)   NOT NULL REFERENCES publicacion (id) ON DELETE CASCADE,
    fecha           TIMESTAMP(0)  NOT NULL DEFAULT now(),
    PRIMARY KEY (usuario_id, publicacion_id)
);

CREATE TABLE evidencia (
    id            VARCHAR(20)   PRIMARY KEY DEFAULT ('EV' || nextval('seq_evidencia')),
    usuario_id    VARCHAR(20)   NOT NULL REFERENCES usuario (id) ON DELETE CASCADE,
    habilidad_id  VARCHAR(20)   REFERENCES habilidad (id) ON DELETE SET NULL,
    titulo        VARCHAR(150)  NOT NULL,
    descripcion   TEXT,
    imagen_url    TEXT,
    fecha         DATE          NOT NULL DEFAULT CURRENT_DATE
);
CREATE INDEX ix_evidencia_usuario ON evidencia (usuario_id);

-- =============================================================================
-- 7. AUDITORÍA (la llenan los triggers; la aplicación nunca escribe aquí)
-- =============================================================================
CREATE TABLE auditoria (
    id             BIGSERIAL    PRIMARY KEY,
    tabla          VARCHAR(40)  NOT NULL,
    operacion      VARCHAR(6)   NOT NULL CHECK (operacion IN ('INSERT', 'UPDATE', 'DELETE')),
    registro       VARCHAR(80)  NOT NULL,
    datos_antes    JSONB,
    datos_despues  JSONB,
    actor          VARCHAR(60)  NOT NULL,
    fecha          TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX ix_auditoria_fecha ON auditoria (fecha DESC);
CREATE INDEX ix_auditoria_tabla ON auditoria (tabla, fecha DESC);

COMMENT ON TABLE cuenta IS 'Supertipo de autenticación: usuarios, empresas y administrador.';
COMMENT ON TABLE usuario_habilidad IS 'Nivel = nº de proyectos donde el usuario aplicó la habilidad (mantenido por trigger).';
COMMENT ON TABLE conexion IS 'Conexión profesional no dirigida; par ordenado (cuenta_a < cuenta_b).';
COMMENT ON TABLE auditoria IS 'Bitácora inmutable generada por triggers sobre postulacion, oferta y empleo.';
