-- =============================================================================
-- 02_functions.sql — Funciones de negocio
-- Una FUNCIÓN recibe parámetros y devuelve un valor o una tabla, y se puede usar
-- dentro de un SELECT. No debe controlar transacciones.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- F1. fn_porcentaje_match(usuario, oferta) -> 0..100
-- Qué tanto encaja un profesional con una vacante. Por cada habilidad exigida:
--   * cumple el nivel mínimo           -> 1 punto
--   * tiene la habilidad pero por debajo -> 0.5 puntos
--   * no la tiene                      -> 0
-- Se usa en las vacantes recomendadas y en el ranking de candidatos.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_porcentaje_match(p_usuario VARCHAR, p_oferta VARCHAR)
RETURNS INTEGER
LANGUAGE sql STABLE
AS $$
    SELECT CASE
             WHEN count(*) = 0 THEN 0
             ELSE round(100.0 * sum(
                    CASE
                      WHEN uh.nivel >= oh.nivel_minimo THEN 1.0
                      WHEN uh.nivel > 0                THEN 0.5
                      ELSE 0
                    END) / count(*))::int
           END
      FROM oferta_habilidad oh
      LEFT JOIN usuario_habilidad uh
             ON uh.habilidad_id = oh.habilidad_id
            AND uh.usuario_id   = p_usuario
     WHERE oh.oferta_id = p_oferta;
$$;

-- -----------------------------------------------------------------------------
-- F2. fn_puntaje_candidato(usuario, oferta) -> entero
-- Puntaje para ordenar candidatos de una vacante:
--   30 por habilidad requerida que tiene + 12 por cada nivel acumulado en ellas
-- + 15 por cada contacto directo que ya trabaja en la empresa
-- + 20 si ya se postuló.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_puntaje_candidato(p_usuario VARCHAR, p_oferta VARCHAR)
RETURNS INTEGER
LANGUAGE sql STABLE
AS $$
    WITH req AS (
        SELECT oh.habilidad_id, uh.nivel
          FROM oferta_habilidad oh
          LEFT JOIN usuario_habilidad uh
                 ON uh.habilidad_id = oh.habilidad_id AND uh.usuario_id = p_usuario
         WHERE oh.oferta_id = p_oferta
    ),
    contactos AS (
        SELECT count(DISTINCT e.usuario_id) AS n
          FROM oferta o
          JOIN empleo e   ON e.empresa_id = o.empresa_id AND e.fecha_fin IS NULL
          JOIN conexion c ON (c.cuenta_a = p_usuario AND c.cuenta_b = e.usuario_id)
                          OR (c.cuenta_b = p_usuario AND c.cuenta_a = e.usuario_id)
         WHERE o.id = p_oferta
    )
    SELECT (count(req.nivel) * 30
          + coalesce(sum(req.nivel), 0) * 12
          + (SELECT n FROM contactos) * 15
          + CASE WHEN EXISTS (SELECT 1 FROM postulacion p
                               WHERE p.usuario_id = p_usuario AND p.oferta_id = p_oferta)
                 THEN 20 ELSE 0 END)::int
      FROM req;
$$;

-- -----------------------------------------------------------------------------
-- F3. fn_ruta_mas_corta(origen, destino, max_saltos, solo_conexiones)
-- Búsqueda en anchura (BFS) sobre la vista v_grafo_aristas. Devuelve el camino
-- más corto entre dos entidades (usuarios, empresas, proyectos, habilidades,
-- ofertas). Con solo_conexiones = true recorre únicamente conexiones entre
-- personas (grados de separación).
-- Es el respaldo en SQL de la consulta shortestPath de Neo4j.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_ruta_mas_corta(
    p_origen          VARCHAR,
    p_destino         VARCHAR,
    p_max_saltos      INT     DEFAULT 8,
    p_solo_conexiones BOOLEAN DEFAULT false
)
RETURNS TABLE (paso INT, nodo_id VARCHAR, rel_tipo VARCHAR, rel_desde VARCHAR, rel_hasta VARCHAR)
LANGUAGE plpgsql STABLE
AS $$
DECLARE
    v_visitados  VARCHAR[] := ARRAY[p_origen];
    v_frontera   VARCHAR[] := ARRAY[p_origen];
    v_nuevos     VARCHAR[];
    v_mapa       JSONB;
    v_padres     JSONB := '{}'::jsonb;
    v_nivel      INT := 0;
    v_encontrado BOOLEAN := false;
    v_actual     VARCHAR;
    v_info       JSONB;
    v_ruta       JSONB := '[]'::jsonb;
BEGIN
    IF p_origen IS NULL OR p_destino IS NULL OR p_origen = p_destino THEN
        RETURN;
    END IF;

    WHILE v_nivel < p_max_saltos AND NOT v_encontrado LOOP
        v_nivel := v_nivel + 1;

        -- Vecinos no visitados de la frontera actual (el grafo se recorre sin dirección)
        SELECT array_agg(s.vecino),
               jsonb_object_agg(s.vecino, jsonb_build_object('p', s.padre, 't', s.tipo, 'o', s.o, 'd', s.d))
          INTO v_nuevos, v_mapa
          FROM (
                SELECT DISTINCT ON (x.vecino) x.vecino, x.padre, x.tipo, x.o, x.d
                  FROM (
                        SELECT a.destino AS vecino, a.origen AS padre, a.tipo, a.origen AS o, a.destino AS d
                          FROM v_grafo_aristas a
                         WHERE a.origen = ANY (v_frontera)
                        UNION ALL
                        SELECT a.origen, a.destino, a.tipo, a.origen, a.destino
                          FROM v_grafo_aristas a
                         WHERE a.destino = ANY (v_frontera)
                       ) x
                 WHERE NOT (x.vecino = ANY (v_visitados))
                   AND (NOT p_solo_conexiones OR x.tipo = 'CONECTA_CON')
                 ORDER BY x.vecino, x.padre
               ) s;

        EXIT WHEN v_nuevos IS NULL;

        v_visitados := v_visitados || v_nuevos;
        v_padres    := v_padres || v_mapa;
        v_frontera  := v_nuevos;
        v_encontrado := p_destino = ANY (v_nuevos);
    END LOOP;

    IF NOT v_encontrado THEN
        RETURN;
    END IF;

    -- Reconstruir el camino desde el destino hacia el origen
    v_actual := p_destino;
    WHILE v_actual <> p_origen LOOP
        v_info := v_padres -> v_actual;
        v_ruta := jsonb_build_array(jsonb_build_object(
                      'n', v_actual, 't', v_info ->> 't', 'o', v_info ->> 'o', 'd', v_info ->> 'd')) || v_ruta;
        v_actual := v_info ->> 'p';
    END LOOP;
    v_ruta := jsonb_build_array(jsonb_build_object('n', p_origen)) || v_ruta;

    RETURN QUERY
        SELECT (r.ord - 1)::int, (r.elem ->> 'n')::varchar, (r.elem ->> 't')::varchar,
               (r.elem ->> 'o')::varchar, (r.elem ->> 'd')::varchar
          FROM jsonb_array_elements(v_ruta) WITH ORDINALITY AS r (elem, ord)
         ORDER BY r.ord;
END;
$$;

-- -----------------------------------------------------------------------------
-- F4. fn_autenticar(login, password) -> (id, tipo, nombre)
-- Valida credenciales contra el hash bcrypt guardado (pgcrypto). La contraseña
-- en texto plano nunca se guarda ni se devuelve.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_autenticar(p_login VARCHAR, p_password VARCHAR)
RETURNS TABLE (id VARCHAR, tipo VARCHAR, nombre VARCHAR)
LANGUAGE sql STABLE
AS $$
    SELECT c.id, c.tipo,
           coalesce(u.nombre, e.nombre, 'Administrador')::varchar
      FROM cuenta c
      LEFT JOIN usuario u ON u.id = c.id
      LEFT JOIN empresa e ON e.id = c.id
     WHERE (c.username = lower(trim(p_login)) OR c.email = lower(trim(p_login)))
       AND c.password_hash = crypt(p_password, c.password_hash);
$$;

-- -----------------------------------------------------------------------------
-- Auxiliar: fn_ciudad_id(texto) -> id de ciudad
-- Recibe textos como 'Bogotá, Colombia' o 'Cali / Híbrido', toma el nombre de la
-- ciudad y devuelve su id; si no existe la crea (get-or-create).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_ciudad_id(p_texto TEXT)
RETURNS SMALLINT
LANGUAGE plpgsql VOLATILE
AS $$
DECLARE
    v_nombre TEXT;
    v_pais   TEXT := 'Colombia';
    v_id     SMALLINT;
BEGIN
    IF p_texto IS NULL OR trim(p_texto) = '' THEN
        RETURN NULL;
    END IF;

    v_nombre := initcap(trim(split_part(split_part(p_texto, '/', 1), ',', 1)));
    IF position(',' IN p_texto) > 0 AND trim(split_part(p_texto, ',', 2)) <> '' THEN
        v_pais := initcap(trim(split_part(split_part(p_texto, ',', 2), '/', 1)));
    END IF;

    SELECT c.id INTO v_id
      FROM ciudad c
     WHERE fn_normalizar(c.nombre) = fn_normalizar(v_nombre)
       AND fn_normalizar(c.pais)   = fn_normalizar(v_pais);

    IF v_id IS NULL THEN
        INSERT INTO ciudad (nombre, pais) VALUES (v_nombre, v_pais)
        ON CONFLICT DO NOTHING
        RETURNING ciudad.id INTO v_id;
        IF v_id IS NULL THEN  -- otra transacción la creó al mismo tiempo
            SELECT c.id INTO v_id FROM ciudad c
             WHERE fn_normalizar(c.nombre) = fn_normalizar(v_nombre)
               AND fn_normalizar(c.pais) = fn_normalizar(v_pais);
        END IF;
    END IF;
    RETURN v_id;
END;
$$;
