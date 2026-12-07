from functools import cache

import yaml

from .paths import CONFIG


@cache
def load(name: str) -> dict:
    return yaml.safe_load((CONFIG / f"{name}.yml").read_text(encoding="utf-8"))


def world() -> dict:
    return load("world")


def agents() -> dict:
    return load("agents")


def lab() -> dict:
    return load("lab")


def designs() -> dict[str, dict]:
    L = lab()
    out = dict(L["designs"])
    for k, v in L["ablations"].items():
        out[k] = {**L["designs"]["platform"], **v}
    return out
