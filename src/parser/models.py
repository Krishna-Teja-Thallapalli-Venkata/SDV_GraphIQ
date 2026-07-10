import json
import os
from dataclasses import dataclass, field, asdict
from typing import Optional, List


@dataclass
class Service:
    service_name: str
    required_services: List[str] = field(default_factory=list)
    exposed_ports: List[int] = field(default_factory=list)
    required_version: Optional[str] = None
    provided_version: Optional[str] = None
    endpoint: Optional[str] = None
    source_files: List[str] = field(default_factory=list)

    repo_url: Optional[str] = None
    git_hash: Optional[str] = None
    langs: List[str] = field(default_factory=list)
    subscribed_signals: List[str] = field(default_factory=list)
    published_signals: List[str] = field(default_factory=list)
    env_vars: dict = field(default_factory=dict)
    process_arguments: List[str] = field(default_factory=list)
    application_type: Optional[str] = None
    runtime: Optional[str] = None
    speculative_deps: List[str] = field(default_factory=list)
    unverified_endpoint: Optional[str] = None
    deprecated_apis: List[str] = field(default_factory=list)

    def to_dict(self):
        d = asdict(self)
        if isinstance(d.get("env_vars"), dict):
            d["env_vars"] = dict(d["env_vars"])
        return d


@dataclass
class ParseResult:
    services: List[Service] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def to_json(self, path: str):
        with open(path, "w") as f:
            json.dump([s.to_dict() for s in self.services], f, indent=2)
        if self.errors:
            errors_path = path.replace(".json", "_errors.json")
            with open(errors_path, "w") as f:
                json.dump(self.errors, f)

    @classmethod
    def from_json(cls, path: str) -> "ParseResult":
        with open(path) as f:
            data = json.load(f)
        errors = []
        errors_path = path.replace(".json", "_errors.json")
        if os.path.isfile(errors_path):
            try:
                with open(errors_path) as f:
                    errors = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        if isinstance(data, dict):
            return cls(
                services=[Service(**d) for d in data.get("services", [])],
                errors=errors or list(data.get("errors", [])),
            )
        return cls(services=[Service(**d) for d in data], errors=errors)
