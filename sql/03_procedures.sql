-- =============================================================================
-- 03_procedures.sql — Procedimientos almacenados (operaciones de negocio)
--
-- Un PROCEDIMIENTO ejecuta una operación completa de varios pasos. Todo lo que
-- hace ocurre dentro de UNA transacción: si cualquier paso falla (RAISE
-- EXCEPTION, violación de FK/CHECK/UNIQUE), PostgreSQL revierte TODOS los
-- cambios (ROLLBACK). Así nunca quedan datos a medias.
--
-- Los errores de negocio usan SQLSTATE 'P0001' con un mensaje claro que la API
-- devuelve tal cual al cliente (HTTP 400).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- P1. sp_registrar_cuenta
-- Crea la cuenta (con contraseña cifrada con bcrypt) y su perfil de usuario o
-- empresa en una sola transacción.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_registrar_cuenta(
    p_tipo         VARCHAR,
    p_username     VARCHAR,
    p_email        VARCHAR,
    p_password     VARCHAR,
    p_nombre       VARCHAR,
    p_ubicacion    VARCHAR DEFAULT NULL,
    p_rol_o_sector VARCHAR DEFAULT NULL,
    p_descripcion  VARCHAR DEFAULT NULL,
    p_avatar       VARCHAR DEFAULT NULL,
    p_color        VARCHAR DEFAULT NULL,
    INOUT p_id     VARCHAR DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_username VARCHAR := lower(trim(p_username));
    v_email    VARCHAR := nullif(lower(trim(coalesce(p_email, ''))), '');
    v_modalidad VARCHAR;
BEGIN
    IF p_tipo NOT IN ('usuario', 'empresa') THEN
        RAISE EXCEPTION 'Tipo de cuenta no válido: %', p_tipo;
    END IF;
    IF coalesce(trim(p_nombre), '') = '' OR coalesce(p_password, '') = '' OR v_username = '' THEN
        RAISE EXCEPTION 'Nombre, usuario y contraseña son obligatorios.';
    END IF;
    IF length(p_password) < 6 THEN
        RAISE EXCEPTION 'La contraseña debe tener al menos 6 caracteres.';
    END IF;
    IF EXISTS (SELECT 1 FROM cuenta WHERE username = v_username) THEN
        RAISE EXCEPTION 'El nombre de usuario "%" ya está registrado.', v_username;
    END IF;
    IF v_email IS NOT NULL AND EXISTS (SELECT 1 FROM cuenta WHERE email = v_email) THEN
        RAISE EXCEPTION 'El correo % ya está registrado.', v_email;
    END IF;

    IF p_tipo = 'usuario' THEN
        p_id := coalesce(p_id, 'U' || nextval('seq_usuario'));
    ELSE
        p_id := coalesce(p_id, 'E' || nextval('seq_empresa'));
    END IF;

    INSERT INTO cuenta (id, tipo, username, email, password_hash)
    VALUES (p_id, p_tipo, v_username, v_email, crypt(p_password, gen_salt('bf', 8)));

    IF p_tipo = 'usuario' THEN
        INSERT INTO usuario (id, nombre, rol_profesional, ciudad_id, bio, avatar_url)
        VALUES (p_id, trim(p_nombre),
                coalesce(nullif(trim(p_rol_o_sector), ''), 'Profesional en Tecnología'),
                fn_ciudad_id(coalesce(nullif(p_ubicacion, ''), 'Barranquilla, Colombia')),
                p_descripcion, nullif(p_avatar, ''));
    ELSE
        v_modalidad := CASE
            WHEN p_ubicacion ILIKE '%remoto%' THEN 'Remoto'
            WHEN p_ubicacion ILIKE '%híbrido%' OR p_ubicacion ILIKE '%hibrido%' THEN 'Híbrido'
            ELSE 'Presencial' END;
        INSERT INTO empresa (id, nombre, sector, ciudad_id, modalidad_sede, descripcion, color, logo_url)
        VALUES (p_id, trim(p_nombre),
                coalesce(nullif(trim(p_rol_o_sector), ''), 'Tecnología'),
                fn_ciudad_id(coalesce(nullif(p_ubicacion, ''), 'Barranquilla, Colombia')),
                v_modalidad, p_descripcion,
                coalesce(nullif(p_color, ''), '#2563eb'), nullif(p_avatar, ''));
    END IF;
END;
$$;

-- -----------------------------------------------------------------------------
-- P2. sp_crear_proyecto
-- Crea el proyecto con sus participantes y habilidades. Al insertar en las
-- tablas puente se disparan los triggers que recalculan el nivel de habilidad
-- de cada participante.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_crear_proyecto(
    p_titulo        VARCHAR,
    p_descripcion   TEXT,
    p_categoria     VARCHAR,
    p_creador       VARCHAR,
    p_participantes VARCHAR[],
    p_habilidades   VARCHAR[],
    INOUT p_id      VARCHAR DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF coalesce(trim(p_titulo), '') = '' THEN
        RAISE EXCEPTION 'El proyecto necesita un título.';
    END IF;
    IF coalesce(cardinality(p_participantes), 0) = 0 OR coalesce(cardinality(p_habilidades), 0) = 0 THEN
        RAISE EXCEPTION 'Un proyecto necesita al menos 1 participante y 1 habilidad.';
    END IF;

    p_id := 'P' || nextval('seq_proyecto');

    INSERT INTO proyecto (id, titulo, descripcion, categoria, creador_id)
    VALUES (p_id, trim(p_titulo), p_descripcion,
            coalesce(nullif(trim(p_categoria), ''), 'Tecnología'),
            (SELECT id FROM usuario WHERE id = p_creador));

    INSERT INTO proyecto_participante (proyecto_id, usuario_id, rol)
    SELECT p_id, x.uid,
           CASE WHEN x.uid = p_creador THEN 'Líder del proyecto' ELSE 'Colaborador' END
      FROM unnest(p_participantes) AS x (uid)
    ON CONFLICT DO NOTHING;

    INSERT INTO proyecto_habilidad (proyecto_id, habilidad_id)
    SELECT DISTINCT p_id, x.hid FROM unnest(p_habilidades) AS x (hid)
    ON CONFLICT DO NOTHING;
END;
$$;

-- -----------------------------------------------------------------------------
-- P3. sp_actualizar_proyecto
-- Solo el creador del proyecto o el administrador pueden editarlo. Sincroniza
-- participantes y habilidades (borra los que ya no están, agrega los nuevos).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_actualizar_proyecto(
    p_id            VARCHAR,
    p_solicitante   VARCHAR,
    p_es_admin      BOOLEAN,
    p_titulo        VARCHAR,
    p_descripcion   TEXT,
    p_categoria     VARCHAR,
    p_participantes VARCHAR[],
    p_habilidades   VARCHAR[]
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_creador VARCHAR;
BEGIN
    SELECT creador_id INTO v_creador FROM proyecto WHERE id = p_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'El proyecto % no existe.', p_id;
    END IF;
    IF NOT coalesce(p_es_admin, false) AND v_creador IS DISTINCT FROM p_solicitante THEN
        RAISE EXCEPTION 'Solo el creador del proyecto o un administrador pueden editarlo.';
    END IF;
    IF coalesce(cardinality(p_participantes), 0) = 0 OR coalesce(cardinality(p_habilidades), 0) = 0 THEN
        RAISE EXCEPTION 'Un proyecto necesita al menos 1 participante y 1 habilidad.';
    END IF;

    UPDATE proyecto
       SET titulo      = coalesce(nullif(trim(p_titulo), ''), titulo),
           descripcion = coalesce(p_descripcion, descripcion),
           categoria   = coalesce(nullif(trim(p_categoria), ''), categoria)
     WHERE id = p_id;

    DELETE FROM proyecto_participante
     WHERE proyecto_id = p_id AND usuario_id <> ALL (p_participantes);
    INSERT INTO proyecto_participante (proyecto_id, usuario_id)
    SELECT p_id, x.uid FROM unnest(p_participantes) AS x (uid)
    ON CONFLICT DO NOTHING;

    DELETE FROM proyecto_habilidad
     WHERE proyecto_id = p_id AND habilidad_id <> ALL (p_habilidades);
    INSERT INTO proyecto_habilidad (proyecto_id, habilidad_id)
    SELECT DISTINCT p_id, x.hid FROM unnest(p_habilidades) AS x (hid)
    ON CONFLICT DO NOTHING;
END;
$$;

-- -----------------------------------------------------------------------------
-- P4. sp_publicar_oferta
-- Crea la vacante y sus habilidades requeridas de forma atómica.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_publicar_oferta(
    p_empresa     VARCHAR,
    p_titulo      VARCHAR,
    p_modalidad   VARCHAR,
    p_salario     NUMERIC,
    p_descripcion TEXT,
    p_habilidades VARCHAR[],
    INOUT p_id    VARCHAR DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM empresa WHERE id = p_empresa) THEN
        RAISE EXCEPTION 'Solo una empresa registrada puede publicar vacantes.';
    END IF;
    IF coalesce(trim(p_titulo), '') = '' THEN
        RAISE EXCEPTION 'La vacante necesita un título.';
    END IF;
    IF coalesce(cardinality(p_habilidades), 0) = 0 THEN
        RAISE EXCEPTION 'Selecciona al menos una habilidad requerida para la vacante.';
    END IF;

    p_id := 'O' || nextval('seq_oferta');

    INSERT INTO oferta (id, empresa_id, titulo, modalidad, salario, descripcion)
    VALUES (p_id, p_empresa, trim(p_titulo),
            coalesce(nullif(trim(p_modalidad), ''), 'Remoto'), p_salario, p_descripcion);

    INSERT INTO oferta_habilidad (oferta_id, habilidad_id, nivel_minimo)
    SELECT DISTINCT p_id, x.hid, 1 FROM unnest(p_habilidades) AS x (hid);
END;
$$;

-- -----------------------------------------------------------------------------
-- P5. sp_contratar_candidato  (el procedimiento central del proyecto)
-- Pasos, todos o ninguno:
--   1. Bloquea la vacante (SELECT ... FOR UPDATE) para que dos reclutadores no
--      contraten a la vez sobre la misma oferta.
--   2. Valida que la vacante exista, sea de la empresa y siga abierta.
--   3. Valida que el candidato no trabaje ya en esa empresa.
--   4. Marca su postulación como 'Contratado' y las demás como 'No seleccionado'.
--   5. Cierra su empleo anterior y crea el nuevo.
--   6. Cierra la vacante.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_contratar_candidato(
    p_usuario    VARCHAR,
    p_empresa    VARCHAR,
    p_oferta     VARCHAR,
    INOUT p_cargo VARCHAR DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_oferta    oferta%ROWTYPE;
    v_empresa   VARCHAR;
BEGIN
    SELECT * INTO v_oferta FROM oferta WHERE id = p_oferta FOR UPDATE;

    IF NOT FOUND OR v_oferta.empresa_id <> p_empresa THEN
        RAISE EXCEPTION 'La vacante % no existe o no pertenece a tu empresa.', p_oferta;
    END IF;
    IF NOT v_oferta.activa THEN
        RAISE EXCEPTION 'La vacante "%" ya fue ocupada y está cerrada.', v_oferta.titulo;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM usuario WHERE id = p_usuario) THEN
        RAISE EXCEPTION 'El candidato % no existe.', p_usuario;
    END IF;

    SELECT e.nombre INTO v_empresa
      FROM empleo em JOIN empresa e ON e.id = em.empresa_id
     WHERE em.usuario_id = p_usuario AND em.empresa_id = p_empresa AND em.fecha_fin IS NULL;
    IF FOUND THEN
        RAISE EXCEPTION 'Este profesional ya forma parte del equipo de %.', v_empresa;
    END IF;

    p_cargo := v_oferta.titulo;

    -- 4. Postulaciones
    INSERT INTO postulacion (usuario_id, oferta_id, estado)
    VALUES (p_usuario, p_oferta, 'Contratado')
    ON CONFLICT (usuario_id, oferta_id) DO UPDATE SET estado = 'Contratado';

    UPDATE postulacion
       SET estado = 'No seleccionado'
     WHERE oferta_id = p_oferta AND usuario_id <> p_usuario
       AND estado IN ('En revisión', 'Destacada');

    -- 5. Empleo: cerrar el vigente y abrir el nuevo
    UPDATE empleo SET fecha_fin = CURRENT_DATE
     WHERE usuario_id = p_usuario AND fecha_fin IS NULL;

    INSERT INTO empleo (usuario_id, empresa_id, oferta_id, cargo)
    VALUES (p_usuario, p_empresa, p_oferta, p_cargo);

    -- 6. Cerrar la vacante
    UPDATE oferta SET activa = false, fecha_cierre = CURRENT_DATE WHERE id = p_oferta;
END;
$$;

-- -----------------------------------------------------------------------------
-- P6. sp_aceptar_conexion
-- Acepta una solicitud pendiente: la marca como aceptada, crea la conexión y
-- convierte los mensajes previos entre ambos en conversación directa.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_aceptar_conexion(p_usuario VARCHAR, p_solicitante VARCHAR)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_usuario = p_solicitante THEN
        RAISE EXCEPTION 'No puedes conectarte contigo mismo.';
    END IF;

    UPDATE solicitud_conexion
       SET estado = 'aceptada'
     WHERE estado = 'pendiente'
       AND ((de_id = p_solicitante AND para_id = p_usuario)
         OR (de_id = p_usuario AND para_id = p_solicitante));

    INSERT INTO conexion (cuenta_a, cuenta_b)
    VALUES (p_usuario, p_solicitante)
    ON CONFLICT DO NOTHING;

    UPDATE mensaje
       SET tipo = 'directo'
     WHERE (de_id = p_usuario AND para_id = p_solicitante)
        OR (de_id = p_solicitante AND para_id = p_usuario);
END;
$$;
