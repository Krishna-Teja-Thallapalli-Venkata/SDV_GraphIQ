"""LLM client for SDV-GraphIQ — OpenAI-compatible API."""
import json
import os
import sys
from typing import Optional


def llm_available():
    """Read env vars live so tests can patch os.environ after import."""
    return bool(
        os.environ.get("SDV_LLM_ENDPOINT", "") and
        os.environ.get("SDV_LLM_API_KEY", "")
    )


def _call_openai_compatible(prompt, system_prompt=None):
    import urllib.request
    endpoint = os.environ.get("SDV_LLM_ENDPOINT", "")
    api_key = os.environ.get("SDV_LLM_API_KEY", "")
    model = os.environ.get("SDV_LLM_MODEL", "gpt-4o-mini")
    timeout = int(os.environ.get("SDV_LLM_TIMEOUT", "15"))
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + api_key,
    }
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    body = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 300,
    }).encode()
    req = urllib.request.Request(
        endpoint, data=body, headers=headers, method="POST"
    )
    resp = urllib.request.urlopen(req, timeout=timeout)
    data = json.loads(resp.read().decode())
    return data["choices"][0]["message"]["content"].strip()


def _parse_llm_response(raw):
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and "explanation" in parsed:
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass
    return {"explanation": raw, "fix": "", "snippet": ""}


def generate_explanation(issue, context):
    if not llm_available():
        return None
    try:
        from src.llm.prompts import build_prompt, SYSTEM_PROMPT
        prompt = build_prompt(issue, context)
        raw = _call_openai_compatible(prompt, SYSTEM_PROMPT)
        result = _parse_llm_response(raw)
        result.setdefault("explanation", raw)
        result.setdefault("fix", "")
        result.setdefault("snippet", "")
        return result
    except Exception as e:
        print(f"[sdv-llm] generate_explanation error: {e}", file=sys.stderr)
        return {"error": str(e)}
