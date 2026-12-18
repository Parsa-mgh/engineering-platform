# Document Dependency Graph

The graph is stored in `core/data/doc_graph.json` using schema `docgraph/v1`.
Top-level fields are `version` (1), `schema`, `updated_at`, `nodes`, and `edges`.
Each node requires `id`, `code`, `title`, `discipline`, `phase`, `format`,
`owner`, and `status`. Each edge requires `from`, `to`, and `rel`;
relations are `derives`, `references`, `constrains`, or `verifies`.

## API

All endpoints require the existing Bearer/API-key authentication. Mutations use the
existing API rate limiter.

- `GET /api/docgraph` and `DELETE /api/docgraph`
- `GET /api/docgraph/nodes`, `POST /api/docgraph/nodes`, `DELETE /api/docgraph/nodes/{node_id}`
- `GET /api/docgraph/edges`, `POST /api/docgraph/edges`, `DELETE /api/docgraph/edges?from=&to=`
- `GET /api/docgraph/impact?doc=&depth=` or `?revision_id=`
- `POST /api/docgraph/validate`

Impact relation severity: derives=regenerate, references=review, constrains=validate,
verifies=retest. Revision impact starts at `INST_INDEX` when tag changes are present.
