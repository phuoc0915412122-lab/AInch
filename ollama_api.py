"""Local-only Ollama HTTP client."""
import json
import urllib.error
import urllib.request

BASE_URL = "http://localhost:11434"


def _request(url, data=None, timeout=300):
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def list_models():
    return [item.get("name", "") for item in _request(BASE_URL + "/api/tags", timeout=5).get("models", [])]


def model_info(model):
    try:
        for item in _request(BASE_URL + "/api/tags", timeout=5).get("models", []):
            if item.get("name", "") == model:
                modified = item.get("modified_at", "")[:16].replace("T", " ")
                return item.get("digest", "")[:12], modified
    except (OSError, ValueError, urllib.error.URLError):
        pass
    return "", ""


def chat(model, system, examples, history, options):
    messages = [{"role": "system", "content": system}]
    for pair in examples:
        messages.extend(({"role": "user", "content": pair["user"]},
                         {"role": "assistant", "content": pair["assistant"]}))
    messages.extend(history[-20:])
    body = json.dumps({"model": model, "messages": messages,
                       "options": options, "stream": False, "think": False}).encode("utf-8")
    result = _request(BASE_URL + "/api/chat", body)
    return result.get("message", {}).get("content", "")
