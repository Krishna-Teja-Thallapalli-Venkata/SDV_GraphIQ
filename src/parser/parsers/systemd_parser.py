import os
import re
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize
from src.parser.version_utils import parse_version


class SystemdParser:
    def parse(self, workspace_dir: str, result: ParseResult):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname.endswith(".service"):
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path: str, result: ParseResult):
        with open(path, encoding="utf-8", errors="ignore") as f:
            content = f.read()

        svc_name_match = re.search(r"Description=(.+)", content)
        svc_name = canonicalize(svc_name_match.group(1).strip()) if svc_name_match else None
        if not svc_name:
            base = os.path.splitext(os.path.basename(path))[0]
            svc_name = canonicalize(base)
        if not svc_name:
            return

        wants = re.findall(r"(?:Wants|After|Requires)=(\S+)", content)
        required = [canonicalize(w.replace(".service", "")) for w in wants]

        version = None
        for env_match in re.finditer(r'Environment="?(\w+)="?([^"]+)"?\s*$', content, re.MULTILINE):
            if "VERSION" in env_match.group(1):
                version = env_match.group(2)
                break

        svc = Service(
            service_name=svc_name,
            required_services=required,
            provided_version=version,
            endpoint=None,
            source_files=[path],
        )
        result.services.append(svc)
