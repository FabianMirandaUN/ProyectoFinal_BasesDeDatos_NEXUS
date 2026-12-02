-- =============================================================================
-- consultas_demo.sql — Guion SQL para mostrar la lógica de la BD en la sustentación
-- Opción A (en vivo, bloque por bloque):  docker compose exec db psql -U nexus -d nexus
--           y pegar cada bloque en la consola.
-- Opción B (todo de una):  docker compose exec -T db psql -U nexus -d nexus < docs/consultas_demo.sql
-- Todo lo que modifica datos va dentro de BEGIN ... ROLLBACK para no dañar la demo.
-- =============================================================================

-- 1. Inventario de objetos programados ----------------------------------------
\dt
SELECT p.proname AS nombre,
       CASE p.prokind WHEN 'p' THEN 'procedimiento' ELSE 'función' END AS tipo,
       l.lanname AS lenguaje
  FROM pg_proc p JOIN pg_language l ON l.oid = p.prolang JOIN pg_namespace n ON n.oid = p.pronamespace
 WHERE n.nspname = 'public' AND p.proname ~ '^(fn|sp)_' ORDER BY 2, 1;
\dv
SELECT event_object_table AS tabla, trigger_name, action_timing AS momento,
       string_agg(event_manipulation, ', ') AS eventos
  FROM information_schema.triggers
 GROUP BY 1, 2, 3 ORDER BY 1, 2;

-- 2. FUNCIONES ----------------------------------------------------------------
SELECT fn_porcentaje_match('U12', 'O6') AS match_santiago,
       fn_puntaje_candidato('U12', 'O6') AS puntaje_santiago,
       fn_porcentaje_match('U10', 'O6') AS match_andres,
       fn_puntaje_candidato('U10', 'O6') AS puntaje_andres;

SELECT * FROM fn_ruta_mas_corta('U12', 'U8', 6, true);   -- grados de separación

SELECT * FROM fn_autenticar('santiago.nunez', 'nexus123'); -- credenciales correctas
SELECT * FROM fn_autenticar('santiago.nunez', 'otra');     -- 0 filas
SELECT username, left(password_hash, 29) || '…' AS hash_bcrypt FROM cuenta LIMIT 3;

-- 3. VISTAS -------------------------------------------------------------------
SELECT nombre, match_pct, score_total, contactos_internos, estado_postulacion
  FROM v_candidatos_oferta
 WHERE oferta_id = 'O6'
 ORDER BY score_total DESC LIMIT 5;

SELECT nombre, demanda_ofertas, uso_proyectos, total_usuarios
  FROM v_habilidades_demanda ORDER BY demanda_ofertas DESC, uso_proyectos DESC LIMIT 5;

-- 4. TRIGGER de niveles (actualización automática) ------------------------------
BEGIN;
SELECT h.nombre, uh.nivel FROM usuario_habilidad uh JOIN habilidad h ON h.id = uh.habilidad_id
 WHERE uh.usuario_id = 'U11' ORDER BY h.nombre;                -- antes
INSERT INTO proyecto_participante (proyecto_id, usuario_id, rol) VALUES ('P6', 'U11', 'QA');
SELECT h.nombre, uh.nivel FROM usuario_habilidad uh JOIN habilidad h ON h.id = uh.habilidad_id
 WHERE uh.usuario_id = 'U11' ORDER BY h.nombre;                -- después: Docker y SQL aparecen, PostgreSQL sube a 2
ROLLBACK;

-- 5. PROCEDIMIENTO con transacción (todo o nada) ---------------------------------
BEGIN;
SELECT set_config('app.actor', 'E5', true);
CALL sp_contratar_candidato('U12', 'E5', 'O6', NULL);
SELECT usuario_id, estado FROM postulacion WHERE oferta_id = 'O6';
SELECT id, activa, fecha_cierre FROM oferta WHERE id = 'O6';
SELECT id, tabla, operacion, registro, actor FROM auditoria ORDER BY id DESC LIMIT 4;  -- 6. TRIGGER de auditoría
CALL sp_contratar_candidato('U10', 'E5', 'O6', NULL);   -- ERROR: la vacante ya está cerrada
ROLLBACK;
SELECT id, activa FROM oferta WHERE id = 'O6';           -- sigue abierta: nada quedó a medias

-- 5b. Atomicidad: falla el ÚLTIMO paso y se deshacen también los anteriores -------
CALL sp_crear_proyecto('Proyecto con error', 'demo', 'Demo', 'U11',
                       ARRAY['U11'], ARRAY['H9', 'H999'], NULL);   -- ERROR: H999 no existe (FK)
SELECT count(*) AS proyectos_creados FROM proyecto WHERE titulo = 'Proyecto con error';  -- 0

-- 7. TRIGGER de validación ------------------------------------------------------
INSERT INTO postulacion (usuario_id, oferta_id) VALUES ('U9', 'O7');  -- ERROR: ya trabaja en esa empresa

-- 8. TRIGGERS de normalización ---------------------------------------------------
BEGIN;
INSERT INTO conexion (cuenta_a, cuenta_b) VALUES ('U8', 'U1');   -- se guarda como (U1, U8)
SELECT * FROM conexion WHERE cuenta_a = 'U1' AND cuenta_b = 'U8';
INSERT INTO mensaje (de_id, para_id, contenido) VALUES ('U1', 'U8', 'Hola') RETURNING id, tipo;  -- directo
ROLLBACK;
