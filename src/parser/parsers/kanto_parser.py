import os
import json
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize


class KantoParser:
    def parse(self, workspace_dir: str, result: ParseResult):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname.endswith(".json") and "kanto" in fname.lower():
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path: str, result: ParseResult):
        with open(path, encoding="utf-8", errors="ignore") as f:
            data = json.load(f)

        svc_name = canonicalize(data.get("name", ""))
        requires = [canonicalize(r) for r in data.get("requires", [])]
        ports = []
        for p in data.get("ports", []):
            host = p.get("host")
            if host:
                ports.append(int(host))

        svc = Service(
            service_name=svc_name,
            required_services=requires,
            exposed_ports=ports,
            provided_version=data.get("version"),
            endpoint=data.get("endpoint"),
            source_files=[path],
        )
        result.services.append(svc)
