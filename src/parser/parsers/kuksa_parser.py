import os
import yaml
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize


class KuksaParser:
    def parse(self, workspace_dir: str, result: ParseResult):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname.endswith((".yaml", ".yml")) and "kuksa" in fname.lower():
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path: str, result: ParseResult):
        with open(path, encoding="utf-8", errors="ignore") as f:
            data = yaml.safe_load(f)

        db = data.get("databroker", data)
        svc_name = canonicalize(db.get("name", "kuksa-databroker"))
        requires = [canonicalize(r) for r in db.get("requires", [])]

        endpoints = db.get("endpoints", {})
        endpoint = None
        ports = []
        for _proto, addr in endpoints.items():
            if ":" in str(addr):
                endpoint = addr
                port_str = addr.split(":")[-1]
                if port_str.isdigit():
                    ports.append(int(port_str))

        svc = Service(
            service_name=svc_name,
            required_services=requires,
            exposed_ports=ports,
            provided_version=db.get("version"),
            endpoint=endpoint,
            source_files=[path],
        )
        result.services.append(svc)
