from typing import Any

from spec2backlog.schema import Backlog, Ticket


def _walk_properties(schema: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """All (model.field, field-schema) pairs in the root and in $defs."""
    models = {"<root>": schema, **schema.get("$defs", {})}
    return [
        (f"{name}.{field}", prop)
        for name, model in models.items()
        for field, prop in model.get("properties", {}).items()
    ]


def test_ticket_schema_has_enums_and_limits() -> None:
    schema = Ticket.model_json_schema()
    props = schema["properties"]
    assert props["type"]["enum"] == ["Story", "Task", "Spike", "Bug"]
    estimate_enums = [opt.get("enum") for opt in props["estimate_points"]["anyOf"]]
    assert [1, 2, 3, 5, 8] in estimate_enums
    assert props["summary"]["maxLength"] == 120
    assert props["acceptance_criteria"]["minItems"] == 1


def test_every_field_has_a_description() -> None:
    pairs = _walk_properties(Backlog.model_json_schema())
    assert pairs, "schema should expose properties"
    missing = [name for name, prop in pairs if not prop.get("description", "").strip()]
    assert missing == []


def test_backlog_schema_covers_all_levels_and_forbids_extras() -> None:
    defs = Backlog.model_json_schema()["$defs"]
    assert {"Epic", "Ticket", "Subtask"} <= set(defs)
    assert all(defs[m]["additionalProperties"] is False for m in ("Epic", "Ticket", "Subtask"))
    assert "subtasks" not in defs["Subtask"]["properties"]
