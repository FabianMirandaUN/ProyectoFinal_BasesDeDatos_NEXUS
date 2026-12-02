-- =============================================================================
-- 04_views.sql — Vistas
-- Una VISTA es una consulta guardada con nombre. La API la consulta como si
-- fuera una tabla, sin repetir los JOIN en el código.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- V1. v_perfil_usuario — perfil completo del profesional (6 tablas)
-- cuenta + usuario + ciudad + empleo vigente + empresa + agregados.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_perfil_usuario AS
SELECT u.id,
       u.nombre,
       u.rol_profesional,
       c.email,
       c.username,
       ci.nombre || ', ' || ci.pais                          AS ubicacion,
       fn_normalizar(ci.nombre)                              AS ciudad_normalizada,
       u.bio,
       u.avatar_url                                          AS avatar,
       u.cv_url,
       em.empresa_id,
       e.nombre                                              AS empresa_nombre,
       em.cargo                                              AS cargo_empresa,
       (SELECT count(*) FROM evidencia ev WHERE ev.usuario_id = u.id)            AS total_evidencias,
       (SELECT coalesce(sum(uh.nivel), 0) FROM usuario_habilidad uh
         WHERE uh.usuario_id = u.id)::int                                        AS puntos_totales,
       (SELECT count(*) FROM conexion cx
         WHERE cx.cuenta_a = u.id OR cx.cuenta_b = u.id)::int                    AS num_conexiones,
       (SELECT count(*) FROM proyecto_participante pp WHERE pp.usuario_id = u.id)::int AS num_proyectos,
       c.creada_en
  FROM usuario u
  JOIN cuenta c       ON c.id = u.id
  LEFT JOIN ciudad ci ON ci.id = u.ciudad_id
  LEFT JOIN empleo em ON em.usuario_id = u.id AND em.fecha_fin IS NULL
  LEFT JOIN empresa e ON e.id = em.empresa_id;

-- -----------------------------------------------------------------------------
-- V2. v_ofertas_detalle — vacante + empresa + salario formateado + postulantes
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_ofertas_detalle AS
SELECT o.id,
       o.titulo,
       o.modalidad,
       o.salario,
       o.moneda,
       CASE WHEN o.salario IS NULL THEN 'A convenir'
            ELSE '$' || replace(to_char(o.salario, 'FM999,999,999,999'), ',', '.') || ' ' || o.moneda
       END                                                   AS salario_texto,
       o.descripcion,
       o.activa,
       o.fecha_publicacion,
       o.fecha_cierre,
       o.empresa_id,
       e.nombre                                              AS empresa_nombre,
       e.color                                               AS empresa_color,
       (SELECT count(*) FROM postulacion p WHERE p.oferta_id = o.id)::int AS num_postulantes,
       (SELECT p.usuario_id FROM postulacion p
         WHERE p.oferta_id = o.id AND p.estado = 'Contratado' LIMIT 1)    AS contratado_id
  FROM oferta o
  JOIN empresa e ON e.id = o.empresa_id;

-- -----------------------------------------------------------------------------
-- V3. v_candidatos_oferta — motor de recomendación para empresas
-- Cruza cada vacante con cada profesional y calcula: habilidades que cumple,
-- detalle por nivel, contactos internos en la empresa, estado de postulación,
-- % de match (F1) y puntaje total (F2). Combina 9 tablas.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_candidatos_oferta AS
SELECT o.id                                      AS oferta_id,
       o.empresa_id,
       u.id                                      AS usuario_id,
       u.nombre,
       u.rol_profesional,
       u.avatar_url                              AS avatar,
       ci.nombre || ', ' || ci.pais              AS ubicacion,
       fn_porcentaje_match(u.id, o.id)           AS match_pct,
       h.habs_cumplidas,
       h.detalle_habs,
       h.suma_niveles                            AS puntos_proyectos,
       k.contactos_internos,
       k.num_contactos_internos,
       (p.usuario_id IS NOT NULL)                AS postulado,
       p.estado                                  AS estado_postulacion,
       coalesce(p.cv_aplicado_url, u.cv_url)     AS cv_aplicado_url,
       coalesce(p.optimizado_ia, false)          AS optimizado_ia,
       EXISTS (SELECT 1 FROM empleo em
                WHERE em.usuario_id = u.id AND em.empresa_id = o.empresa_id
                  AND em.fecha_fin IS NULL)      AS trabaja_en_empresa,
       fn_puntaje_candidato(u.id, o.id)          AS score_total
  FROM oferta o
 CROSS JOIN usuario u
  LEFT JOIN ciudad ci      ON ci.id = u.ciudad_id
  LEFT JOIN postulacion p  ON p.usuario_id = u.id AND p.oferta_id = o.id
 CROSS JOIN LATERAL (
        SELECT count(uh.habilidad_id)::int AS habs_cumplidas,
               coalesce(array_agg(hb.nombre || ' (Nivel ' || uh.nivel || ')' ORDER BY uh.nivel DESC)
                        FILTER (WHERE uh.habilidad_id IS NOT NULL), '{}') AS detalle_habs,
               coalesce(sum(uh.nivel), 0)::int AS suma_niveles
          FROM oferta_habilidad oh
          JOIN habilidad hb ON hb.id = oh.habilidad_id
          LEFT JOIN usuario_habilidad uh
                 ON uh.habilidad_id = oh.habilidad_id AND uh.usuario_id = u.id
         WHERE oh.oferta_id = o.id
       ) h
 CROSS JOIN LATERAL (
        SELECT coalesce(array_agg(DISTINCT uc.nombre), '{}') AS contactos_internos,
               count(DISTINCT uc.id)::int AS num_contactos_internos
          FROM empleo em
          JOIN usuario uc  ON uc.id = em.usuario_id
          JOIN conexion cx ON (cx.cuenta_a = u.id AND cx.cuenta_b = uc.id)
                           OR (cx.cuenta_b = u.id AND cx.cuenta_a = uc.id)
         WHERE em.empresa_id = o.empresa_id AND em.fecha_fin IS NULL
       ) k
 WHERE h.habs_cumplidas > 0 OR p.usuario_id IS NOT NULL;

-- -----------------------------------------------------------------------------
-- V4. v_habilidades_demanda — analítica: demanda vs. oferta de cada habilidad
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_habilidades_demanda AS
SELECT h.id,
       h.nombre,
       h.categoria,
       (SELECT count(*) FROM oferta_habilidad oh JOIN oferta o ON o.id = oh.oferta_id
         WHERE oh.habilidad_id = h.id AND o.activa)::int                AS demanda_ofertas,
       (SELECT count(*) FROM proyecto_habilidad ph
         WHERE ph.habilidad_id = h.id)::int                             AS uso_proyectos,
       (SELECT count(*) FROM usuario_habilidad uh
         WHERE uh.habilidad_id = h.id)::int                             AS total_usuarios
  FROM habilidad h;

-- -----------------------------------------------------------------------------
-- V5. v_ranking_influencia — profesionales más influyentes de la red
-- score = conexiones*3 + proyectos*4 + habilidades*2
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_ranking_influencia AS
SELECT u.id,
       u.nombre,
       u.rol_profesional AS rol,
       u.avatar_url      AS avatar,
       x.conexiones,
       x.proyectos,
       x.num_habilidades,
       (x.conexiones * 3 + x.proyectos * 4 + x.num_habilidades * 2) AS score_influencia
  FROM usuario u
 CROSS JOIN LATERAL (
        SELECT (SELECT count(*) FROM conexion c WHERE c.cuenta_a = u.id OR c.cuenta_b = u.id)::int AS conexiones,
               (SELECT count(*) FROM proyecto_participante pp WHERE pp.usuario_id = u.id)::int    AS proyectos,
               (SELECT count(*) FROM usuario_habilidad uh WHERE uh.usuario_id = u.id)::int        AS num_habilidades
       ) x;

-- -----------------------------------------------------------------------------
-- V6 y V7. Proyección del modelo relacional como grafo (nodos y aristas).
-- Alimentan la sincronización hacia Neo4j y la función fn_ruta_mas_corta.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_grafo_nodos AS
SELECT id, 'Usuario'::varchar AS etiqueta, nombre::varchar AS nombre, avatar_url AS avatar FROM usuario
UNION ALL
SELECT id, 'Empresa', nombre, logo_url FROM empresa
UNION ALL
SELECT id, 'Habilidad', nombre, NULL FROM habilidad
UNION ALL
SELECT id, 'Proyecto', titulo, NULL FROM proyecto
UNION ALL
SELECT id, 'Oferta', titulo, NULL FROM oferta;

CREATE OR REPLACE VIEW v_grafo_aristas AS
SELECT c.cuenta_a AS origen, c.cuenta_b AS destino, 'CONECTA_CON'::varchar AS tipo,
       jsonb_build_object('desde', to_char(c.desde, 'YYYY')) AS props
  FROM conexion c
 WHERE EXISTS (SELECT 1 FROM cuenta x WHERE x.id = c.cuenta_a AND x.tipo <> 'admin')
   AND EXISTS (SELECT 1 FROM cuenta x WHERE x.id = c.cuenta_b AND x.tipo <> 'admin')
UNION ALL
SELECT em.usuario_id, em.empresa_id, 'TRABAJA_EN',
       jsonb_build_object('cargo', em.cargo, 'desde', to_char(em.fecha_inicio, 'YYYY'))
  FROM empleo em WHERE em.fecha_fin IS NULL
UNION ALL
SELECT pp.usuario_id, pp.proyecto_id, 'PARTICIPA_EN', jsonb_build_object('rol', pp.rol)
  FROM proyecto_participante pp
UNION ALL
SELECT ph.proyecto_id, ph.habilidad_id, 'USA_HABILIDAD', '{}'::jsonb
  FROM proyecto_habilidad ph
UNION ALL
SELECT uh.usuario_id, uh.habilidad_id, 'TIENE_HABILIDAD', jsonb_build_object('nivel', uh.nivel)
  FROM usuario_habilidad uh
UNION ALL
SELECT o.empresa_id, o.id, 'PUBLICA', jsonb_build_object('fecha', o.fecha_publicacion::text)
  FROM oferta o
UNION ALL
SELECT oh.oferta_id, oh.habilidad_id, 'REQUIERE', jsonb_build_object('nivel_minimo', oh.nivel_minimo)
  FROM oferta_habilidad oh
UNION ALL
SELECT p.usuario_id, p.oferta_id, 'POSTULA_A', jsonb_build_object('estado', p.estado)
  FROM postulacion p;
