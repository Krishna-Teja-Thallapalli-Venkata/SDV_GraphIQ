import os
import json
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize


class MWComConfigParser:
    def parse(self, workspace_dir, result):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname == "mw_com_config.json":
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path, result):
        with open(path, encoding="utf-8", errors="ignore") as f:
            data = json.load(f)

        services_config = data.get("services", {}) if isinstance(data, dict) else {}
        for svc_name, svc_info in services_config.items():
            cn = canonicalize(svc_name)
            info = svc_info if isinstance(svc_info, dict) else {}
            deps = []
            for dep in info.get("depends_on", []):
                dep_cn = canonicalize(dep)
                if dep_cn and dep_cn != cn:
                    deps.append(dep_cn)

            svc = Service(
                service_name=cn,
                required_services=deps,
                source_files=[path],
                endpoint=info.get("endpoint", ""),
                exposed_ports=info.get("ports", []),
                speculative_deps=[canonicalize(d) for d in info.get("speculative_deps", [])],
                unverified_endpoint=info.get("unverified_endpoint", ""),
                deprecated_apis=info.get("deprecated_apis", []),
            )
            existing = self._find_service(result.services, cn)
            if not existing:
                result.services.append(svc)
            else:
                existing.required_services = list(set(existing.required_services + deps))
                if path not in existing.source_files:
                    existing.source_files.append(path)

    def _find_service(self, services, name):
        for s in services:
            if s.service_name == name:
                return s
        return None
