# Engineering platform architecture

## Layers

```text
P&ID inputs
   |
   v
core/extractors/       -> extracted tags and drawing elements
   |
   v
core/models/           -> shared engineering data contracts
   |
   v
core/engineering_rules/ -> deterministic engineering decisions
   |
   v
core/templates_engine/ -> customer-specific document rendering
   |
   v
Excel / CAD / Word / PDF deliverables
```

## Dependency direction

Dependencies flow inward from adapters and renderers toward shared models. Extractors
produce model-compatible data; engineering rules consume models and must remain pure
Python; renderers consume model data and must not import engineering-rule internals.
Shared models never depend on extractors, rules, APIs, or rendering libraries.

## Models contract

Each model is a standard-library dataclass with explicit type hints, `to_dict()`,
and `from_dict()`. Serialized values are JSON-compatible dictionaries. Models
describe facts and decisions; they do not perform I/O or infer missing engineering data.
