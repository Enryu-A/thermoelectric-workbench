"""Join the input schema to a reference route. Dependencies describe artifacts, never run order."""
from pathlib import Path

from .._inputs import STAGES, need, skeleton
from .config import read_json

ROUTES = read_json(Path(__file__).with_name("stages.json"))
need(ROUTES.keys() == STAGES.keys(), "workflow catalog and templates differ")


def catalog():
    return {name: {**ROUTES[name], **spec,
                   "card": skeleton(name)} for name, spec in STAGES.items()}


def pathway(stage):
    order = []
    def visit(key, ancestors):
        need(key not in ancestors, "cyclic stage reference")
        for dep in ROUTES[key]["needs"]:
            visit(dep, ancestors | {key})
        if key not in order:
            order.append(key)
    visit(stage, set())
    return order
