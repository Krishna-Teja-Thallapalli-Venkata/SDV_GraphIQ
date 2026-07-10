import os
import re
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize


class ModuleBazelParser:
    def parse(self, workspace_dir: str, result: ParseResult):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname == "MODULE.bazel":
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path: str, result: ParseResult):
        with open(path, encoding="utf-8", errors="ignore") as f:
            content = f.read()

        module_match = re.search(r'module\s*\(\s*name\s*=\s*"([^"]+)"', content)
        module_name = canonicalize(module_match.group(1)) if module_match else None

        deps = re.findall(
            r'bazel_dep\s*\(\s*name\s*=\s*"([^"]+)"(?:\s*,\s*version\s*=\s*"([^"]*)")?',
            content,
        )

        includes = re.findall(r'include\s*\(\s*"([^"]+)"', content)

        if module_name:
            dep_names = []
            for dep_name, dep_version in deps:
                cn = canonicalize(dep_name)
                if cn not in (module_name, "") and cn not in dep_names:
                    dep_names.append(cn)

            svc = Service(
                service_name=module_name,
                required_services=dep_names,
                source_files=[path],
            )
            existing = self._find_service(result.services, module_name)
            if not existing:
                result.services.append(svc)

        for include_path in includes:
            included = os.path.join(os.path.dirname(path), include_path.lstrip("/"))
            if os.path.isfile(included):
                self._parse_file(included, result)

    def _find_service(self, services, name):
        for s in services:
            if s.service_name == name:
                return s
        return None
