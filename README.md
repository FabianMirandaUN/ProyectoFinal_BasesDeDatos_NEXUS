# NexusPro · Red profesional sobre PostgreSQL + Neo4j

Proyecto Final de **Bases de Datos** — Universidad del Norte, Departamento de Ingeniería de Sistemas.

NexusPro conecta profesionales, empresas, proyectos y vacantes. El nivel de cada habilidad se
**gana con proyectos reales**, las empresas reciben un **ranking de candidatos** calculado dentro
de la base de datos y cada contratación es una **transacción atómica** auditada por triggers.

| Componente | Tecnología |
|---|---|
| Base de datos principal | PostgreSQL 16 · 22 tablas en 3FN · 7 vistas · funciones · procedimientos · 8 triggers |
| Motor NoSQL adicional | Neo4j 5 (modelo de lectura para consultas de grafo, opcional) |
| API / app | Python 3.12 · Flask · gunicorn · psycopg 3 |
| Contenedores | Docker + docker-compose (app + db + neo4j, red `nexus_net`, 3 volúmenes) |

---

## 1. Cómo ejecutarlo

Requisitos: **Docker Desktop** (Docker Engine + Compose v2.20 o superior) y los puertos 8000, 7474 y 7687 libres.

```bash
# (opcional) copia las variables de entorno y cámbialas si quieres
cp .env.example .env

docker compose up --build -d     # construye la app y levanta los 3 contenedores
docker compose ps                # db y neo4j deben quedar "healthy", app "Up (healthy)"
```

| Qué | Dónde |
|---|---|
| Aplicación web | http://localhost:8000 |
| Documentación interactiva de la API (Swagger) | http://localhost:8000/docs |
| Neo4j Browser (opcional) | http://localhost:7474 — usuario `neo4j`, clave `nexus_graph_2026` |

**Cuentas de demo** (contraseña `nexus123`): `yael.amari`, `santiago.nunez`, `andres.gomez`… ·
empresas `caribedata`, `salford`… · administrador `admin` / `admin123`.

La **primera vez** que arranca, PostgreSQL ejecuta en orden los scripts de `sql/` (montados en
`/docker-entrypoint-initdb.d`). Si cambias un script y no ves el cambio es porque el volumen ya
existe: bórralo con `docker compose down -v` y vuelve a subir.

```bash
docker compose logs -f app                              # registros de la API
docker compose exec db psql -U nexus -d nexus           # consola SQL dentro del contenedor
docker compose down                                     # detener (los datos se conservan)
docker compose down -v                                  # detener y BORRAR los volúmenes
```

Para dejar los datos como al inicio sin reiniciar nada: botón **Restaurar datos** del administrador
o `POST /api/seed` (ejecuta `CALL sp_restaurar_datos_demo()`).

## 2. Estructura del repositorio

```
proyecto/
├── docker-compose.yml          3 servicios: db (PostgreSQL), neo4j, app
├── .env.example                variables de entorno (copiar a .env)
├── README.md
├── app/
│   ├── Dockerfile              python:3.12-slim + gunicorn, usuario sin privilegios
│   ├── requirements.txt
│   └── src/                    código de la API
│       ├── app.py              arranque, estado general, auditoría, manejo de errores
│       ├── db.py               pool de conexiones, transacciones, traducción de errores SQL → HTTP
│       ├── graph.py            proyección a Neo4j + respaldo en PostgreSQL
│       ├── api_cuentas.py      login, registro, CRUD de usuarios y empresas
│       ├── api_red.py          proyectos, vacantes, contratación, recomendaciones, grafo
│       ├── api_social.py       publicaciones, mensajes, conexiones, búsqueda
│       ├── cv.py               hoja de vida adaptada (Gemini opcional)
│       ├── templates/          interfaz web
│       └── static/             librerías locales, imágenes, Swagger (/docs)
├── sql/
│   ├── 01_schema.sql           tablas, restricciones e índices
│   ├── 02_functions.sql        funciones
│   ├── 03_procedures.sql       procedimientos almacenados
│   ├── 04_views.sql            vistas
│   ├── 05_triggers.sql         triggers
│   └── 06_seed.sql             datos de prueba
├── docs/
│   ├── diagrama_er.png         modelo relacional completo (generado desde la BD)
│   ├── arquitectura.png
│   ├── consultas_demo.sql      guion SQL de la sustentación
│   ├── consultas_neo4j.cypher
│   └── NexusPro.postman_collection.json
├── tests/test_api.py           75 verificaciones de punta a punta
└── tools/                      generadores de diagramas, imágenes y CSS
```

## 3. Lógica dentro de la base de datos

| Tipo | Objeto | Para qué |
|---|---|---|
| Función | `fn_porcentaje_match(usuario, oferta)` | % de encaje con una vacante (1 punto si cumple el nivel mínimo, 0.5 si tiene la habilidad por debajo) |
| Función | `fn_puntaje_candidato(usuario, oferta)` | Puntaje del ranking: habilidades, niveles, contactos internos, postulación |
| Función | `fn_ruta_mas_corta(origen, destino, …)` | BFS en PL/pgSQL sobre `v_grafo_aristas`; respaldo de `shortestPath` de Neo4j |
| Función | `fn_autenticar(login, password)` | Valida contra hash bcrypt (pgcrypto) |
| Procedimiento | `sp_contratar_candidato` | Bloquea la vacante (`FOR UPDATE`), valida, actualiza postulaciones, cierra empleo anterior, crea el nuevo y cierra la vacante — todo o nada |
| Procedimiento | `sp_crear_proyecto` / `sp_actualizar_proyecto` | Proyecto + participantes + habilidades en una transacción; control de autoría |
| Procedimiento | `sp_publicar_oferta`, `sp_registrar_cuenta`, `sp_aceptar_conexion` | Operaciones de varias tablas atómicas |
| Vista | `v_candidatos_oferta` | Ranking de candidatos (9 tablas + 2 funciones) |
| Vista | `v_perfil_usuario`, `v_ofertas_detalle`, `v_habilidades_demanda`, `v_ranking_influencia`, `v_grafo_nodos`, `v_grafo_aristas` | Lecturas listas para la API, la analítica y la proyección a Neo4j |
| Trigger | `trg_niveles_participante`, `trg_niveles_proyecto_habilidad` | Recalculan el nivel de habilidad al entrar o salir de proyectos |
| Trigger | `trg_validar_postulacion` | Impide postularse a vacantes cerradas o a la propia empresa |
| Trigger | `trg_auditoria_postulacion / _oferta / _empleo` | Bitácora JSONB antes/después con el actor de la API |
| Trigger | `trg_conexion_normalizar`, `trg_mensaje_tipo` | Evitan conexiones duplicadas A-B/B-A y clasifican mensajes |

## 4. Pruebas

```bash
pip install requests
python tests/test_api.py          # con la app arriba en http://localhost:8000
```

Para revisar la lógica en SQL: `docker compose exec -T db psql -U nexus -d nexus < docs/consultas_demo.sql`.

## 5. Decisiones y limitaciones conocidas

* **PostgreSQL es la fuente de verdad.** Neo4j se reconstruye desde las vistas `v_grafo_*` después de
  cada escritura; si Neo4j no está disponible la app sigue funcionando y el camino más corto lo
  calcula `fn_ruta_mas_corta`.
* El puerto de PostgreSQL **no se publica**: el cliente solo habla con la API.
* Las contraseñas se guardan con bcrypt; la API valida credenciales pero **no emite sesiones/tokens**
  (el rol activo lo indica la interfaz). Un siguiente paso sería JWT y autorización por rol en la API.
* La interfaz no depende de internet: Tailwind, fuentes e íconos se sirven localmente
  (`tools/frontend` reconstruye el CSS con `npm install && npm run build:css`).
* La hoja de vida adaptada usa Gemini solo si existe `GEMINI_API_KEY`; sin clave se arma con plantilla.
# ProyectoFinal_BasesDeDatos_NEXUS
