// Consultas para el Neo4j Browser (http://localhost:7474 · usuario neo4j · clave de NEO4J_PASSWORD)
// El grafo se reconstruye solo desde PostgreSQL (vistas v_grafo_nodos y v_grafo_aristas).

// 1. Ver todo el grafo proyectado
MATCH (n:Nexus)-[r]->(m:Nexus) RETURN n, r, m;

// 2. Conteo por tipo de nodo y de relación
MATCH (n:Nexus) RETURN [l IN labels(n) WHERE l <> 'Nexus'][0] AS tipo, count(*) AS total ORDER BY total DESC;
MATCH ()-[r]->() RETURN type(r) AS relacion, count(*) AS total ORDER BY total DESC;

// 3. Camino más corto entre Andrés (U10) y NovaGraph Systems (E4)
MATCH (a:Nexus {id: 'U10'}), (b:Nexus {id: 'E4'})
MATCH p = shortestPath((a)-[*..8]-(b)) RETURN p;

// 4. Grados de separación entre Santiago (U12) y Daniel (U8) solo por conexiones
MATCH (a:Usuario {id: 'U12'}), (b:Usuario {id: 'U8'})
MATCH p = shortestPath((a)-[:CONECTA_CON*..6]-(b)) RETURN p, length(p) AS grados;

// 5. Contactos de mis contactos que trabajan en una empresa con vacantes abiertas
MATCH (yo:Usuario {id: 'U12'})-[:CONECTA_CON]-(:Usuario)-[:CONECTA_CON]-(c:Usuario)-[:TRABAJA_EN]->(e:Empresa)-[:PUBLICA]->(o:Oferta)
WHERE c <> yo RETURN DISTINCT c.nombre AS contacto, e.nombre AS empresa, o.nombre AS vacante;
