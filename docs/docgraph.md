# Document dependency graph
Stored in `core/data/doc_graph.json`: version, schema, updated_at, nodes and edges. Nodes have unique id and document metadata; edges have from, to and rel. Relations: derives, references, constrains, verifies. Validation reports duplicate IDs, unknown endpoints, invalid relations and cycles without crashing.
## API
All endpoints use existing bearer/API-key authentication and shared rate limiting.
- GET/DELETE /api/docgraph
- GET/POST /api/docgraph/nodes; DELETE /api/docgraph/nodes/{node_id}
- GET/POST /api/docgraph/edges; DELETE /api/docgraph/edges?source=&target=
- GET /api/docgraph/impact?doc=&depth=
- GET /api/docgraph/impact?revision_id=
- POST /api/docgraph/validate
