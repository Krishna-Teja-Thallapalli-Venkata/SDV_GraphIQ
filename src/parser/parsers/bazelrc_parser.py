import os
import re
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize


class BazelrcParser:
    def parse(self, workspace_dir, result):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname in (".bazelrc", "bazelrc"):
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path, result):
        with open(path, encoding="utf-8", errors="ignore") as f:
            content = f.read()

        defines = {}  # key -> value from --define flags
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") or not stripped:
                continue
            parts = stripped.split()
            if len(parts) < 2:
                continue
            cmd = parts[0]
            for part in parts[1:]:
                # extract --define=KEY=VALUE or --define KEY=VALUE
                m = re.match(r"--define[=\s]+(\w+)=(.+)", part)
                if m:
                    defines[m.group(1)] = m.group(2).strip()

        if defines:
            svc_name = canonicalize(os.path.basename(os.path.dirname(path)) or "bazelrc_workspace")
            existing = next((s for s in result.services if s.service_name == svc_name), None)
            if existing:
                existing.env_vars.update(defines)
            else:
                svc = Service(
                    service_name=svc_name,
                    source_files=[path],
                    env_vars=defines,
                )
                result.services.append(svc)
