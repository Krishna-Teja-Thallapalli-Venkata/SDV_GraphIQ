import os
import yaml
import re
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize
from src.parser.version_utils import extract_version_constraint


class DockerComposeParser:
    def parse(self, workspace_dir: str, result: ParseResult):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname in ("docker-compose.yaml", "docker-compose.yml"):
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path: str, result: ParseResult):
        with open(path, encoding="utf-8", errors="ignore") as f:
            data = yaml.safe_load(f)

        services_data = data.get("services", {})
        for name, svc_config in services_data.items():
            svc_name = canonicalize(name)
            depends = [canonicalize(d) for d in svc_config.get("depends_on", [])]
            ports = []
            for p in svc_config.get("ports", []):
                p_str = str(p)
                if ":" in p_str:
                    host = p_str.split(":")[0]
                    if host.isdigit():
                        ports.append(int(host))

            env = svc_config.get("environment", {})
            if isinstance(env, list):
                env_dict = {}
                for item in env:
                    if "=" in item:
                        k, v = item.split("=", 1)
                        env_dict[k] = v
                env = env_dict

            endpoint = None
            required_version = None
            for k, v in env.items():
                if "ADDR" in k or "HOST" in k or "ENDPOINT" in k:
                    endpoint = v
                if "VERSION" in k or "REQUIRES" in k:
                    _svc, ver = extract_version_constraint(v)
                    if ver:
                        required_version = ver

            svc = Service(
                service_name=svc_name,
                required_services=depends,
                exposed_ports=ports,
                required_version=required_version,
                endpoint=endpoint,
                source_files=[path],
            )
            result.services.append(svc)
