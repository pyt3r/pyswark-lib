import random
from pathlib import Path

from pyswark.gluedb.container import SimpleContainer


def sample_payloads(names: str = "abc", seed: int = 42) -> dict[str, dict]:
    rng = random.Random(seed)
    return {name: {"key": name, "v": rng.randint(1, 10_000)} for name in names}


def buildSimpleContainer(
    parent,
    container_name: str = "sample.gluedbc",
    input_names: str = "abc",
    output_names: str = "d",
):
    simple = SimpleContainer.create(Path(parent) / container_name)

    for name, payload in sample_payloads(input_names).items():
        simple.add_slot(f"{name}.json", payload)

    for name in output_names:
        simple.add_slot(f"{name}.pjson")

    return simple
