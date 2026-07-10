import os
import json
from src.parser.models import Service, ParseResult
from src.parser.normalizer import canonicalize


class LifecycleConfigParser:
    def parse(self, workspace_dir: str, result: ParseResult):
        for root, _dirs, files in os.walk(workspace_dir):
            if ".git" in root.split(os.sep):
                continue
            for fname in files:
                if fname.endswith(".json") and "launch_manager" in fname.lower():
                    path = os.path.join(root, fname)
                    self._parse_file(path, result)

    def _parse_file(self, path: str, result: ParseResult):
        with open(path, encoding="utf-8", errors="ignore") as f:
            data = json.load(f)

        defaults = data.get("defaults", {})
        global_env = (defaults.get("deployment_config", {}) or {}).get(
            "environmental_variables", {}
        ) or {}
        global_bin_dir = (defaults.get("deployment_config", {}) or {}).get(
            "bin_dir", ""
        )

        components = data.get("components", {})
        for comp_name, comp_info in components.items():
            cn = canonicalize(comp_name)
            props = comp_info.get("component_properties", {}) or {}
            deploy = comp_info.get("deployment_config", {}) or {}

            binary_name = props.get("binary_name", comp_name)
            full_binary_path = os.path.join(global_bin_dir, binary_name) if global_bin_dir else binary_name

            env_vars = dict(global_env)
            comp_env = deploy.get("environmental_variables", {}) or {}
            env_vars.update(comp_env)

            app_profile = props.get("application_profile", {}) or {}
            app_type = app_profile.get("application_type", "")
            process_args = props.get("process_arguments", [])

            subscribed = props.get("subscribed_signals", props.get("subscribes_to", [])) or []
            published = props.get("published_signals", []) or []

            svc = Service(
                service_name=cn,
                required_services=[],
                source_files=[path],
                env_vars=env_vars,
                process_arguments=process_args,
                application_type=app_type,
                runtime="native",
                endpoint=full_binary_path,
                subscribed_signals=subscribed,
                published_signals=published,
            )
            existing = self._find_service(result.services, cn)
            if not existing:
                result.services.append(svc)
            else:
                existing.env_vars.update(env_vars)
                if path not in existing.source_files:
                    existing.source_files.append(path)

    def _find_service(self, services, name):
        for s in services:
            if s.service_name == name:
                return s
        return None
