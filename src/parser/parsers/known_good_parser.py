import os
import json
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize


class KnownGoodParser:
    def parse(self, workspace_dir: str, result: ParseResult):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname == "known_good.json":
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path: str, result: ParseResult):
        with open(path, encoding="utf-8", errors="ignore") as f:
            data = json.load(f)

        modules = data.get("modules", {})
        for category, mods in modules.items():
            for mod_name, mod_info in mods.items():
                cn = canonicalize(mod_name)
                repo_url = mod_info.get("repo", "")
                git_hash = mod_info.get("hash", "")
                metadata = mod_info.get("metadata", {}) or {}
                langs = metadata.get("langs", [])

                extra_config = metadata.get("extra_test_config", []) or []
                build_deps = []
                for cfg in extra_config:
                    dep_match = __import__("re").search(r"@(\w+)", str(cfg))
                    if dep_match:
                        dep_cn = canonicalize(dep_match.group(1))
                        if dep_cn != cn:
                            build_deps.append(dep_cn)

                existing = self._find_service(result.services, cn)
                if existing:
                    existing.repo_url = existing.repo_url or repo_url
                    existing.git_hash = existing.git_hash or git_hash
                    if langs:
                        existing.langs = list(set(existing.langs + langs))
                    if build_deps:
                        existing.required_services = list(
                            set(existing.required_services + build_deps)
                        )
                    if path not in existing.source_files:
                        existing.source_files.append(path)
                else:
                    svc = Service(
                        service_name=cn,
                        required_services=build_deps,
                        repo_url=repo_url,
                        git_hash=git_hash,
                        langs=langs,
                        source_files=[path],
                    )
                    result.services.append(svc)

    def _find_service(self, services, name):
        for s in services:
            if s.service_name == name:
                return s
        return None
