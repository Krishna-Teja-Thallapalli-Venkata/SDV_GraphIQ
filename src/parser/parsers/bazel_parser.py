import os
import re
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize


class BazelParser:
    def parse(self, workspace_dir: str, result: ParseResult):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname in ("BUILD", "BUILD.bazel"):
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path: str, result: ParseResult):
        with open(path, encoding="utf-8", errors="ignore") as f:
            content = f.read()

        binaries = re.finditer(
            r'(cc_binary|cc_library|java_binary|py_binary)\s*\(\s*name\s*=\s*"(\w+)"',
            content,
        )
        for match in binaries:
            svc_name = canonicalize(match.group(2))
            deps_section = re.search(
                r'name\s*=\s*"' + re.escape(match.group(2)) + r'".*?deps\s*=\s*\[(.*?)\]',
                content,
                re.DOTALL,
            )
            required = []
            version_req = None
            if deps_section:
                deps_text = deps_section.group(1)
                dep_matches = re.findall(r'"([^"]+)"', deps_text)
                for dep in dep_matches:
                    dep_clean = dep.split("//")[-1].split(":")[-1]
                    cn = canonicalize(dep_clean)
                    if cn not in (svc_name, ""):
                        required.append(cn)

            svc = Service(
                service_name=svc_name,
                required_services=required,
                source_files=[path],
            )
            result.services.append(svc)
