-- =============================================================================
-- 05_triggers.sql — Triggers
-- Un TRIGGER es código que la base de datos ejecuta sola cuando ocurre un
-- INSERT, UPDATE o DELETE sobre una tabla. En PostgreSQL cada trigger llama a
-- una función que retorna "trigger".
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Auxiliar: recalcula los niveles de habilidad de UN usuario.
-- nivel = nº de proyectos donde participa que usan esa habilidad.
-- Si la agregó a mano en su perfil (es_manual) conserva al menos nivel 1.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_recalcular_niveles(p_usuario VARCHAR)
RETURNS VOID
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM usuario WHERE id = p_usuario) THEN
        RETURN;  -- el usuario se está borrando en cascada
    END IF;

    -- 1. Habilidades usadas en proyectos: insertar o actualizar el nivel
    INSERT INTO usuario_habilidad AS uh (usuario_id, habilidad_id, nivel, es_manual)
    SELECT p_usuario, ph.habilidad_id, count(DISTINCT pp.proyecto_id), false
      FROM proyecto_participante pp
      JOIN proyecto_habilidad ph ON ph.proyecto_id = pp.proyecto_id
     WHERE pp.usuario_id = p_usuario
     GROUP BY ph.habilidad_id
    ON CONFLICT (usuario_id, habilidad_id) DO UPDATE
       SET nivel = GREATEST(EXCLUDED.nivel, CASE WHEN uh.es_manual THEN 1 ELSE 0 END),
           actualizado_en = now()
     WHERE uh.nivel IS DISTINCT FROM GREATEST(EXCLUDED.nivel, CASE WHEN uh.es_manual THEN 1 ELSE 0 END);

    -- 2. Habilidades que ya no usa en ningún proyecto
    UPDATE usuario_habilidad uh
       SET nivel = 1, actualizado_en = now()
     WHERE uh.usuario_id = p_usuario AND uh.es_manual AND uh.nivel <> 1
       AND NOT EXISTS (SELECT 1 FROM proyecto_participante pp
                         JOIN proyecto_habilidad ph ON ph.proyecto_id = pp.proyecto_id
                        WHERE pp.usuario_id = p_usuario AND ph.habilidad_id = uh.habilidad_id);

    DELETE FROM usuario_habilidad uh
     WHERE uh.usuario_id = p_usuario AND NOT uh.es_manual
       AND NOT EXISTS (SELECT 1 FROM proyecto_participante pp
                         JOIN proyecto_habilidad ph ON ph.proyecto_id = pp.proyecto_id
                        WHERE pp.usuario_id = p_usuario AND ph.habilidad_id = uh.habilidad_id);
END;
$$;

-- -----------------------------------------------------------------------------
-- T1. trg_niveles_participante  (ACTUALIZACIÓN AUTOMÁTICA)
-- Al agregar o quitar a alguien de un proyecto, su nivel en cada habilidad del
-- proyecto sube o baja solo. Antes esto lo hacía Python recalculando TODO el
-- grafo en cada carga de pantalla.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_trg_niveles_participante()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP IN ('INSERT', 'UPDATE') THEN
        PERFORM fn_recalcular_niveles(NEW.usuario_id);
    END IF;
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.usuario_id <> NEW.usuario_id) THEN
        PERFORM fn_recalcular_niveles(OLD.usuario_id);
    END IF;
    RETURN NULL;  -- AFTER trigger: el valor de retorno se ignora
END;
$$;

CREATE TRIGGER trg_niveles_participante
AFTER INSERT OR UPDATE OF usuario_id, proyecto_id OR DELETE ON proyecto_participante
FOR EACH ROW EXECUTE FUNCTION fn_trg_niveles_participante();

-- -----------------------------------------------------------------------------
-- T2. trg_niveles_proyecto_habilidad  (ACTUALIZACIÓN AUTOMÁTICA)
-- Si a un proyecto se le agrega o quita una habilidad, se recalcula el nivel de
-- todos sus participantes.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_trg_niveles_proyecto()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_proyecto VARCHAR := coalesce(NEW.proyecto_id, OLD.proyecto_id);
    v_uid      VARCHAR;
BEGIN
    FOR v_uid IN SELECT usuario_id FROM proyecto_participante WHERE proyecto_id = v_proyecto LOOP
        PERFORM fn_recalcular_niveles(v_uid);
    END LOOP;
    RETURN NULL;
END;
$$;

CREATE TRIGGER trg_niveles_proyecto_habilidad
AFTER INSERT OR DELETE ON proyecto_habilidad
FOR EACH ROW EXECUTE FUNCTION fn_trg_niveles_proyecto();

-- -----------------------------------------------------------------------------
-- T3. trg_validar_postulacion  (VALIDACIÓN)
-- Rechaza postulaciones a vacantes cerradas o a empresas donde la persona ya
-- trabaja. La regla vive en la BD: ningún cliente (API, psql, otra app) la
-- puede saltar.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_trg_validar_postulacion()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_oferta oferta%ROWTYPE;
BEGIN
    SELECT * INTO v_oferta FROM oferta WHERE id = NEW.oferta_id;

    IF NOT v_oferta.activa THEN
        RAISE EXCEPTION 'La vacante "%" está cerrada y ya no recibe postulaciones.', v_oferta.titulo
              USING ERRCODE = 'P0001';
    END IF;

    IF EXISTS (SELECT 1 FROM empleo em
                WHERE em.usuario_id = NEW.usuario_id
                  AND em.empresa_id = v_oferta.empresa_id
                  AND em.fecha_fin IS NULL) THEN
        RAISE EXCEPTION 'Ya trabajas en esta empresa; no puedes postularte a sus vacantes.'
              USING ERRCODE = 'P0001';
    END IF;

    NEW.fecha := coalesce(NEW.fecha, CURRENT_DATE);
    RETURN NEW;  -- BEFORE trigger: se inserta la fila (posiblemente modificada)
END;
$$;

CREATE TRIGGER trg_validar_postulacion
BEFORE INSERT ON postulacion
FOR EACH ROW EXECUTE FUNCTION fn_trg_validar_postulacion();

-- -----------------------------------------------------------------------------
-- T4. trg_auditoria_*  (AUDITORÍA)
-- Función genérica reutilizada por 3 triggers. Guarda quién cambió qué, cuándo,
-- y el antes/después en JSONB. Los argumentos del trigger indican qué columnas
-- forman la clave del registro. El "actor" lo envía la API con
-- set_config('app.actor', ...) dentro de la misma transacción.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_trg_auditoria()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_fila  JSONB := to_jsonb(coalesce(NEW, OLD));
    v_clave TEXT  := '';
    i       INT;
BEGIN
    FOR i IN 0 .. TG_NARGS - 1 LOOP
        v_clave := v_clave || CASE WHEN i > 0 THEN ' → ' ELSE '' END || (v_fila ->> TG_ARGV[i]);
    END LOOP;

    -- No registrar UPDATE que no cambian nada
    IF TG_OP = 'UPDATE' AND to_jsonb(OLD) = to_jsonb(NEW) THEN
        RETURN NULL;
    END IF;

    INSERT INTO auditoria (tabla, operacion, registro, datos_antes, datos_despues, actor)
    VALUES (TG_TABLE_NAME, TG_OP, v_clave,
            CASE WHEN TG_OP <> 'INSERT' THEN to_jsonb(OLD) END,
            CASE WHEN TG_OP <> 'DELETE' THEN to_jsonb(NEW) END,
            coalesce(nullif(current_setting('app.actor', true), ''), current_user));
    RETURN NULL;
END;
$$;

CREATE TRIGGER trg_auditoria_postulacion
AFTER INSERT OR UPDATE OR DELETE ON postulacion
FOR EACH ROW EXECUTE FUNCTION fn_trg_auditoria('usuario_id', 'oferta_id');

CREATE TRIGGER trg_auditoria_oferta
AFTER UPDATE OR DELETE ON oferta
FOR EACH ROW EXECUTE FUNCTION fn_trg_auditoria('id');

CREATE TRIGGER trg_auditoria_empleo
AFTER INSERT OR UPDATE OR DELETE ON empleo
FOR EACH ROW EXECUTE FUNCTION fn_trg_auditoria('usuario_id', 'empresa_id');

-- -----------------------------------------------------------------------------
-- T5. trg_conexion_normalizar  (VALIDACIÓN / NORMALIZACIÓN)
-- La conexión A-B es la misma que B-A: se guarda siempre con el id menor en
-- cuenta_a para que la PRIMARY KEY impida duplicados en cualquier dirección.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_trg_conexion_normalizar()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_tmp VARCHAR;
BEGIN
    IF NEW.cuenta_a = NEW.cuenta_b THEN
        RAISE EXCEPTION 'Una cuenta no puede conectarse consigo misma.' USING ERRCODE = 'P0001';
    END IF;
    IF NEW.cuenta_a > NEW.cuenta_b THEN
        v_tmp := NEW.cuenta_a;
        NEW.cuenta_a := NEW.cuenta_b;
        NEW.cuenta_b := v_tmp;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_conexion_normalizar
BEFORE INSERT ON conexion
FOR EACH ROW EXECUTE FUNCTION fn_trg_conexion_normalizar();

-- -----------------------------------------------------------------------------
-- T6. trg_mensaje_tipo  (REGLA DE NEGOCIO AUTOMÁTICA)
-- Si emisor y receptor están conectados el mensaje es 'directo'; si no, llega a
-- la bandeja de 'solicitud' del receptor.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_trg_mensaje_tipo()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.tipo := CASE
        WHEN EXISTS (SELECT 1 FROM conexion c
                      WHERE c.cuenta_a = LEAST(NEW.de_id, NEW.para_id)
                        AND c.cuenta_b = GREATEST(NEW.de_id, NEW.para_id))
        THEN 'directo' ELSE 'solicitud' END;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_mensaje_tipo
BEFORE INSERT ON mensaje
FOR EACH ROW EXECUTE FUNCTION fn_trg_mensaje_tipo();
