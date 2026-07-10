#!/usr/bin/env python3
"""SDV-GraphIQ HTTP API server (zero dependencies — uses only stdlib)."""

import json
import os
import sys
import subprocess
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from urllib.parse import parse_qs

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from policy import evaluate_tier
from feedback.store import (record_feedback, get_all_feedback, log_override,
                             update_issue_details, update_outcome, get_feedback_stats)
from explain import explain_issue
from remediation.store import (
    create_remediation, get_remediation, get_all_remediations,
    approve_remediation, merge_remediation,
)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLES = os.path.join(ROOT, "samples")
TEMP_DIR = os.environ.get("TEMP", "/tmp")


def run_pipeline():
    services_out = os.path.join(TEMP_DIR, "sdv-services.json")
    issues_out = os.path.join(TEMP_DIR, "sdv-issues.json")
    subprocess.run([sys.executable, "src/parser/run.py", SAMPLES, "--output", services_out],
                   cwd=ROOT, capture_output=True, timeout=30)
    subprocess.run([sys.executable, "src/analyze.py", services_out, "--output", issues_out],
                   cwd=ROOT, capture_output=True, timeout=30)
    with open(issues_out) as f:
        return json.load(f)


def _get_config_type(source_files):
    for f in source_files:
        name = os.path.basename(f).lower()
        if name == "docker-compose.yaml" or name == "docker-compose.yml":
            return "container"
        if name in ("build", "build.bazel"):
            return "build_target"
        if name.endswith(".service"):
            return "systemd"
        if name == "module.bazel":
            return "bazel_module"
        if name == "known_good.json":
            return "registry"
        if "launch_manager" in name and name.endswith(".json"):
            return "lifecycle"
    return "unknown"


def build_graph(issues, services=None):
    svc_names = set()
    for iss in issues:
        svc_names.add(iss.get("source_service", ""))
        tgt = iss.get("target_service", [])
        if isinstance(tgt, list):
            svc_names.update(tgt)
        else:
            svc_names.add(tgt)
    svc_names.discard("")

    svc_map = {}
    if services:
        for s in services:
            name = s.get("service_name", s.get("id", ""))
            if name:
                svc_map[name] = s

    nodes = []
    for s in sorted(svc_names):
        svc_issues = [i for i in issues if i.get("source_service") == s]
        if svc_issues:
            tier = min((evaluate_tier(i)["tier"] for i in svc_issues),
                       key=lambda t: int(t[1:]))
        else:
            tier = "T5"
        color_map = {"T1": "#f85149", "T2": "#d29922", "T3": "#db6d28",
                     "T4": "#e8a838", "T5": "#8b949e"}
        svc = svc_map.get(s, {})
        config_type = _get_config_type(svc.get("source_files", []))
        nodes.append({"id": s, "label": s,
                      "tier": tier, "color": color_map.get(tier, "#8b949e"),
                      "issue_count": len(svc_issues),
                      "config_type": config_type,
                      "provided_version": svc.get("provided_version", ""),
                      "required_version": svc.get("required_version", ""),
                      "endpoint": svc.get("endpoint", ""),
                      "exposed_ports": svc.get("exposed_ports", []),
                      "required_services": svc.get("required_services", []),
                      "source_files": svc.get("source_files", []),
                      "runtime": svc.get("runtime", ""),
                      "application_type": svc.get("application_type", "")})

    edges = []
    for iss in issues:
        src = iss.get("source_service", "")
        tgt = iss.get("target_service", [])
        if isinstance(tgt, list):
            for t in tgt:
                if t and t != src:
                    edges.append({"source": src, "target": t,
                                  "type": iss["type"], "label": iss["type"]})
        elif tgt and tgt != src:
            edges.append({"source": src, "target": tgt,
                          "type": iss["type"], "label": iss["type"]})

    unique_edges = []
    seen_edges = set()
    for e in edges:
        key = (e["source"], e["target"], e["type"])
        if key not in seen_edges:
            seen_edges.add(key)
            unique_edges.append(e)

    return {"nodes": nodes, "edges": unique_edges}


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, path):
        filepath = os.path.join(ROOT, "ui", path.lstrip("/"))
        if not os.path.isfile(filepath):
            filepath = os.path.join(ROOT, "ui", "index.html")
        ext = os.path.splitext(filepath)[1]
        mime_map = {".html": "text/html", ".js": "application/javascript",
                    ".css": "text/css", ".png": "image/png", ".svg": "image/svg+xml"}
        content_type = mime_map.get(ext, "application/octet-stream")
        try:
            with open(filepath, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except FileNotFoundError:
            self.send_error(404)

    def _load_services(self):
        services_out = os.path.join(TEMP_DIR, "sdv-services.json")
        issues_out = os.path.join(TEMP_DIR, "sdv-issues.json")
        subprocess.run([sys.executable, "src/parser/run.py", SAMPLES, "--output", services_out],
                       cwd=ROOT, capture_output=True, timeout=30)
        subprocess.run([sys.executable, "src/analyze.py", services_out, "--output", issues_out],
                       cwd=ROOT, capture_output=True, timeout=30)
        with open(issues_out) as f:
            issues = json.load(f)
        services = []
        if os.path.isfile(services_out):
            with open(services_out) as f:
                svc_data = json.load(f)
                if isinstance(svc_data, list):
                    services = svc_data
        return issues, services

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/issues":
            issues = run_pipeline()
            enriched = [evaluate_tier(i) for i in issues]
            self._send_json(enriched)
        elif parsed.path == "/api/graph":
            issues, services = self._load_services()
            graph = build_graph(issues, services)
            self._send_json(graph)
        elif parsed.path == "/api/services":
            issues, services = self._load_services()
            self._send_json(services)
        elif parsed.path == "/api/feedback":
            self._send_json(get_all_feedback())
        elif parsed.path == "/api/feedback/stats":
            self._send_json(get_feedback_stats())
        elif parsed.path == "/api/gate":
            issues = run_pipeline()
            enriched = [evaluate_tier(i) for i in issues]
            blocks = [i for i in enriched if i["blocks_ci"]]
            self._send_json({"total": len(enriched), "blocks": len(blocks), "issues": enriched})
        elif parsed.path == "/api/remediations":
            self._send_json(get_all_remediations())
        elif parsed.path.startswith("/api/remediation/"):
            rid = parsed.path.split("/")[-1]
            rec = get_remediation(rid)
            if rec:
                self._send_json(rec)
            else:
                self._send_json({"status": "error", "message": "not found"}, 404)
        elif parsed.path == "/":
            self._serve_static("index.html")
        else:
            self._serve_static(parsed.path.lstrip("/"))

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode() if length else "{}"
        data = json.loads(body) if body else {}
        parsed = urlparse(self.path)

        if parsed.path == "/api/feedback":
            issue_id = data.get("issue_id", "")
            confirmed = data.get("confirmed", False)
            if issue_id:
                record_feedback(issue_id, confirmed)
                issue_type = data.get("issue_type", "")
                source_service = data.get("source_service", "")
                target_service = data.get("target_service", "")
                tier = data.get("tier", "")
                confidence = data.get("confidence", 0.0)
                if issue_type and source_service:
                    update_issue_details(issue_id, issue_type, source_service, target_service, tier, confidence)
                self._send_json({"status": "ok", "issue_id": issue_id, "confirmed": confirmed})
            else:
                self._send_json({"status": "error", "message": "issue_id required"}, 400)

        elif parsed.path == "/api/explain-issue":
            issue = data.get("issue", {})
            if not issue:
                self._send_json({"status": "error", "message": "issue required"}, 400)
            else:
                known_services = None
                try:
                    services_out = os.path.join(TEMP_DIR, "sdv-services.json")
                    if os.path.isfile(services_out):
                        with open(services_out) as f:
                            svc_data = json.load(f)
                            if isinstance(svc_data, list):
                                known_services = sorted(set(
                                    s.get("service_name", s.get("id", ""))
                                    for s in svc_data if s.get("service_name") or s.get("id")
                                ))
                except Exception:
                    pass
                explanation = explain_issue(issue, known_services)
                self._send_json({"status": "ok", "explanation": explanation})

        elif parsed.path == "/api/feedback/outcome":
            issue_id = data.get("issue_id", "")
            if not issue_id:
                self._send_json({"status": "error", "message": "issue_id required"}, 400)
            else:
                update_outcome(
                    issue_id,
                    pr_merged=data.get("pr_merged"),
                    root_cause_match=data.get("root_cause_match"),
                    estimated_cost_prevented=data.get("estimated_cost_prevented"),
                )
                self._send_json({"status": "ok", "issue_id": issue_id})

        elif parsed.path == "/api/override":
            log_override()
            self._send_json({"status": "ok", "message": "override logged"})

        elif parsed.path == "/api/remediation/start":
            issue = data.get("issue", {})
            if not issue:
                self._send_json({"status": "error", "message": "issue required"}, 400)
            else:
                rec = create_remediation(issue)
                self._send_json({"status": "ok", "remediation": rec})

        elif parsed.path.startswith("/api/remediation/") and parsed.path.endswith("/approve"):
            rid = parsed.path.split("/")[-2]
            rec = approve_remediation(rid)
            if rec:
                self._send_json({"status": "ok", "remediation": rec})
            else:
                self._send_json({"status": "error", "message": "remediation not found"}, 404)

        elif parsed.path.startswith("/api/remediation/") and parsed.path.endswith("/merge"):
            rid = parsed.path.split("/")[-2]
            rec = merge_remediation(rid)
            if rec:
                self._send_json({"status": "ok", "remediation": rec})
            else:
                self._send_json({"status": "error", "message": "remediation not found"}, 404)

        else:
            self._send_json({"status": "error", "message": "not found"}, 404)

    def log_message(self, format, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"SDV-GraphIQ API at http://localhost:{port}")
    print(f"  GET /api/issues  — run pipeline + list issues")
    print(f"  GET /api/graph   — dependency graph")
    print(f"  GET /            — UI")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
