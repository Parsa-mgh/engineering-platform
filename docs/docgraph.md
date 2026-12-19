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

## Revision-aware cause/effect impact

The helpers `cause_effect_affected_from_revision(changes, graph=None)` and
`affected_by_tags(tags)` provide tag-driven impact checks for the cause/effect
matrix.

- `cause_effect_affected_from_revision` takes a list of change dictionaries.
  Each dictionary may contain a `tag` key; blank or missing tags are ignored.
  An optional `graph` dictionary can be supplied for deterministic testing or
  custom graph evaluation. It returns a dictionary with `affected` (boolean),
  `changed_tags` (the relevant cause/effect tags), and
  `affected_documents` (the matrix and downstream document impact records).
  When no relevant tag is present, it returns `affected: false` and empty
  tag/document lists.
- `affected_by_tags` takes a list of tag strings and returns a list of
  affected document IDs. It returns an empty list when none of the tags can
  participate in cause/effect logic; otherwise it returns `CE_MATRIX` followed
  by its downstream document IDs.

A tag is considered relevant when its normalized hyphen-separated tokens
intersect the configured cause tags or the tokens in configured safety
subsystems. The helpers do not infer an effect from arbitrary tag text.

For downstream impact, each traversed dependency edge contributes its configured
severity: `derives=regenerate`, `references=review`, `constrains=validate`,
and `verifies=retest`. The returned downstream record carries the severity
of the edge by which that document is reached (the graph walk retains the
shortest discovered path); severity is not numerically accumulated or escalated
across the whole path. The root `CE_MATRIX` record is marked `review`.

Graph cycles are reported by graph validation and traversal guards against
revisiting a node already present in the current path. A cycle therefore does
not make these impact lookups fatal or cause an infinite traversal. (A
`derives` edge that introduces a new cycle is separately rejected when adding
an edge; other relationship cycles are saved with a warning.)
