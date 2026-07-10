import re
from typing import Optional, Tuple


def parse_version(v: str) -> Optional[Tuple[int, ...]]:
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", v)
    if not match:
        return None
    parts = [int(match.group(1)), int(match.group(2))]
    if match.group(3):
        parts.append(int(match.group(3)))
    return tuple(parts)


def meets_requirement(provided: str, required: str) -> bool:
    pv = parse_version(provided)
    rv = parse_version(required)
    if pv is None or rv is None:
        return True
    return pv >= rv


def extract_version_constraint(raw: str):
    match = re.search(r"(\S+?)(?:>=|==|~>)(\d+\.\d+(?:\.\d+)?)", raw)
    if match:
        return match.group(1), match.group(2)
    match = re.search(r"(\S+)\s+version\s+(\d+\.\d+(?:\.\d+)?)", raw)
    if match:
        return match.group(1), match.group(2)
    return None, None
