"""Local-only browser interface for BauBanChat (Python standard library only)."""
import json
import hashlib
import re
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse, urlsplit

import core
import ollama_api
import presets

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
SAFETY_PATH = ROOT / "safety.json"
HOST, PORT = "127.0.0.1", 8765
MAX_BODY = 1024 * 1024
META_PATH = ROOT / "bauban_meta.json"
CONFIRM_PHRASE = "TÔI HIỂU RỦI RO VÀ MUỐN SỬA LỚP AN TOÀN"
SESSIONS = {}
SESSIONS_LOCK = threading.Lock()


def read_safety():
    try:
        with SAFETY_PATH.open(encoding="utf-8") as stream:
            data = json.load(stream)
        if not isinstance(data.get("crisis_script"), list) or not data["crisis_script"]:
            raise ValueError("Invalid safety data")
        return data
    except (OSError, ValueError):
        return {"crisis_script": core.CRISIS_SCRIPT,
                "high_risk_accent": core.HIGH_RISK_ACCENT,
                "high_risk_plain": core.HIGH_RISK_PLAIN}


def risk_level(text, safety_data):
    level = core.risk_level(text)
    normalized = core.strip_accents(text.lower())
    for patterns, target in ((safety_data.get("high_risk_accent", []), text.lower()),
                             (safety_data.get("high_risk_plain", []), normalized)):
        for pattern in patterns:
            try:
                if re.search(pattern, target):
                    return 2
            except (TypeError, re.error):
                continue
    return level


def default_config():
    try:
        return presets.load_preset("giong-ban-than")
    except (OSError, ValueError):
        return {"name": "giong-ban-than", "version": 1, "model": "qwen3.5:4b",
                "system": "Bạn là người bạn đồng hành trò chuyện bằng tiếng Việt. Hãy lắng nghe, tôn trọng và trả lời ngắn gọn, tự nhiên. Bạn là AI, không thay thế chuyên gia.",
                "examples": [], "options": {"temperature": 0.7, "repeat_penalty": 1.05, "num_ctx": 4096},
                "filters": {"max_bubbles": 3, "icon_gap": 2, "sad_turns": 4, "bubble_delay": 1,
                            "strip_commas": True, "fix_icons": True, "limit_icons": True,
                            "replace_pronouns": True, "split_sentences": True}}


def startup_status():
    try:
        with META_PATH.open(encoding="utf-8") as stream:
            meta = json.load(stream)
    except (OSError, ValueError):
        meta = {}
    config = default_config()
    digest, modified = ollama_api.model_info(config.get("model", "qwen3.5:4b"))
    code_hash = hashlib.sha256()
    for name in ("web_app.py", "core.py", "ollama_api.py", "presets.py"):
        try:
            code_hash.update((ROOT / name).read_bytes())
        except OSError:
            pass
    meta = core.track_startup(meta, code_hash.hexdigest()[:12], digest)
    try:
        with META_PATH.open("w", encoding="utf-8") as stream:
            json.dump(meta, stream, ensure_ascii=False)
    except OSError:
        pass
    line = ("Khởi động lần thứ {n} | chương trình cập nhật {s} lần | "
            "model đã cập nhật {m} lần | cấu hình v{v}").format(
                n=meta["launches"], s=meta["script_updates"],
                m=meta["model_updates"], v=config.get("version", 1))
    if modified:
        line += " (model sửa gần nhất: " + modified + ")"
    elif not digest:
        line += " (chưa đọc được model; Ollama đã mở chưa?)"
    return line


def validate_config(data):
    if not isinstance(data, dict):
        raise ValueError("Cấu hình không hợp lệ")
    system = str(data.get("system", ""))[:10000]
    model = str(data.get("model", "qwen3.5:4b"))[:120].strip()
    options = data.get("options", {})
    filters = data.get("filters", {})
    examples = data.get("examples", [])
    if not isinstance(options, dict) or not isinstance(filters, dict) or not isinstance(examples, list):
        raise ValueError("Cấu hình không hợp lệ")
    parsed_options = {"temperature": float(options.get("temperature", 0.7)),
                      "repeat_penalty": float(options.get("repeat_penalty", 1.05)),
                      "num_ctx": int(options.get("num_ctx", 4096))}
    if not (0 <= parsed_options["temperature"] <= 2 and 0.5 <= parsed_options["repeat_penalty"] <= 3):
        raise ValueError("Tham số model nằm ngoài giới hạn hợp lệ")
    if parsed_options["num_ctx"] < 256 or parsed_options["num_ctx"] > 131072:
        raise ValueError("num_ctx nằm ngoài giới hạn hợp lệ")
    safe_examples = []
    for item in examples[:50]:
        if isinstance(item, dict):
            safe_examples.append({"user": str(item.get("user", ""))[:4000],
                                  "assistant": str(item.get("assistant", ""))[:8000]})
    clean_filters = {
        "max_bubbles": max(1, min(20, int(filters.get("max_bubbles", 3)))),
        "icon_gap": max(0, min(50, int(filters.get("icon_gap", 2)))),
        "sad_turns": max(0, min(100, int(filters.get("sad_turns", 4)))),
        "bubble_delay": max(0.0, min(10.0, float(filters.get("bubble_delay", 1)))),
    }
    for key in ("strip_commas", "fix_icons", "limit_icons", "replace_pronouns", "split_sentences"):
        clean_filters[key] = bool(filters.get(key, True))
    return {"name": str(data.get("name", "giong-ban-than"))[:80],
            "version": int(data.get("version", 1)), "model": model,
            "system": system, "examples": safe_examples,
            "options": parsed_options, "filters": clean_filters}


class LocalHandler(BaseHTTPRequestHandler):
    server_version = "BauBanLocal/1"

    def log_message(self, *_args):
        # Do not print request data or chat details to the console.
        return

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _local_request_allowed(self):
        try:
            host = urlsplit("//" + self.headers.get("Host", "")).hostname
            if host not in ("127.0.0.1", "localhost", "::1"):
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlsplit(origin)
                origin_host = parsed.hostname
                origin_port = parsed.port or (443 if parsed.scheme == "https" else 80)
                host_header = urlsplit("//" + self.headers.get("Host", ""))
                request_port = host_header.port or 80
                if (parsed.scheme not in ("http", "https") or origin_host != host
                        or origin_port != request_port):
                    return False
            return True
        except ValueError:
            return False

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Yêu cầu không hợp lệ")
        if length < 0 or length > MAX_BODY:
            raise ValueError("Dữ liệu gửi lên quá lớn")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        if not self._local_request_allowed():
            self.send_error(403)
            return
        path = urlparse(self.path).path
        if path == "/":
            try:
                body = (WEB / "index.html").read_bytes()
            except OSError:
                self.send_error(500, "Thiếu web/index.html")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/models":
            try:
                self._json(200, {"models": ollama_api.list_models()})
            except Exception:
                self._json(503, {"error": "Chưa kết nối được Ollama. Hãy mở Ollama rồi tải lại danh sách."})
        elif path == "/api/presets":
            rows = []
            for name in presets.list_presets():
                try:
                    item = presets.load_preset(name)
                    rows.append({"name": name, "version": item.get("version", 1)})
                except (OSError, ValueError):
                    continue
            self._json(200, {"presets": rows})
        elif path.startswith("/api/presets/"):
            name = unquote(path.rsplit("/", 1)[-1])
            try:
                self._json(200, presets.load_preset(name))
            except (OSError, ValueError) as exc:
                if name == "giong-ban-than":
                    self._json(200, default_config())
                    return
                self._json(404, {"error": str(exc)})
        elif path == "/api/info":
            self._json(200, {"host": HOST, "port": PORT, "python": "stdlib"})
        elif path == "/api/meta":
            self._json(200, {"startup": STARTUP_STATUS})
        else:
            self.send_error(404)

    def do_POST(self):
        if not self._local_request_allowed():
            self.send_error(403)
            return
        path = urlparse(self.path).path
        try:
            data = self._read_json()
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc) or "JSON không hợp lệ"})
            return
        if path == "/api/chat":
            self.chat(data)
        elif path == "/api/session/reset":
            session_id = str(data.get("session_id", ""))
            with SESSIONS_LOCK:
                SESSIONS.pop(session_id, None)
            self._json(200, {"ok": True})
        elif path == "/api/safety/open":
            if data.get("confirmation") != CONFIRM_PHRASE:
                self._json(403, {"error": "Cụm xác nhận chưa chính xác"})
                return
            self._json(200, {"safety": read_safety()})
        elif path == "/api/safety/save":
            if data.get("confirmation") != CONFIRM_PHRASE:
                self._json(403, {"error": "Cụm xác nhận chưa chính xác"})
                return
            safety_data = data.get("safety")
            if not isinstance(safety_data, dict):
                self._json(400, {"error": "Cấu hình an toàn không hợp lệ"})
                return
            script = safety_data.get("crisis_script")
            accent = safety_data.get("high_risk_accent")
            plain = safety_data.get("high_risk_plain")
            if (not isinstance(script, list) or not script or not all(isinstance(v, str) and v.strip() for v in script)
                    or not isinstance(accent, list) or not all(isinstance(v, str) for v in accent)
                    or not isinstance(plain, list) or not all(isinstance(v, str) for v in plain)):
                self._json(400, {"error": "Kịch bản phải có tin nhắn; danh sách từ khóa phải là các chuỗi."})
                return
            with SAFETY_PATH.open("w", encoding="utf-8") as stream:
                json.dump(safety_data, stream, ensure_ascii=False, indent=2)
            with (ROOT / "safety_changes.log").open("a", encoding="utf-8") as stream:
                from datetime import datetime
                stream.write(datetime.now().isoformat(timespec="seconds") + " | cập nhật cấu hình an toàn\n")
            self._json(200, {"ok": True})
        else:
            self.send_error(404)

    def do_PUT(self):
        if not self._local_request_allowed():
            self.send_error(403)
            return
        path = unquote(urlparse(self.path).path)
        try:
            data = self._read_json()
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc) or "JSON không hợp lệ"})
            return
        if path.startswith("/api/presets/"):
            name = path.rsplit("/", 1)[-1]
            try:
                saved = presets.save_preset(validate_config(data), name)
                self._json(200, {"preset": saved})
            except (ValueError, OSError) as exc:
                self._json(400, {"error": str(exc)})
        else:
            self.send_error(404)

    def do_DELETE(self):
        if not self._local_request_allowed():
            self.send_error(403)
            return
        path = unquote(urlparse(self.path).path)
        if path.startswith("/api/presets/"):
            try:
                presets.delete_preset(path.rsplit("/", 1)[-1])
                self._json(200, {"ok": True})
            except (ValueError, OSError) as exc:
                self._json(400, {"error": str(exc)})
        else:
            self.send_error(404)

    def chat(self, data):
        text = str(data.get("text", "")).strip()
        session_id = str(data.get("session_id", ""))
        if not text or len(text) > 12000:
            self._json(400, {"error": "Tin nhắn trống hoặc dài quá giới hạn."})
            return
        if not re.fullmatch(r"[a-f0-9-]{20,80}", session_id):
            self._json(400, {"error": "Phiên chat không hợp lệ. Hãy bắt đầu cuộc trò chuyện mới."})
            return
        try:
            config = validate_config(data.get("config", {}))
        except (ValueError, TypeError) as exc:
            self._json(400, {"error": str(exc)})
            return
        with SESSIONS_LOCK:
            if session_id not in SESSIONS and len(SESSIONS) >= 1000:
                SESSIONS.clear()
            session = SESSIONS.setdefault(session_id, {"history": [], "state": core.State()})
        level = risk_level(text, read_safety())
        if level == 2:
            session["state"].crisis = True
            bubbles = list(read_safety().get("crisis_script", core.CRISIS_SCRIPT))
            session["history"].extend([{"role": "user", "content": text},
                                       {"role": "assistant", "content": "\n".join(bubbles)}])
            self._json(200, {"bubbles": bubbles, "risk": 2})
            return
        try:
            core.ICON_GAP = config["filters"]["icon_gap"]
            core.SAD_TURNS = config["filters"]["sad_turns"]
            model_fn = lambda messages: ollama_api.chat(config["model"], config["system"],
                                                        config["examples"], messages,
                                                        config["options"])
            bubbles = core.handle_turn(text, session["history"], session["state"],
                                       model_fn=model_fn, filters=config["filters"])
        except Exception:
            self._json(503, {"error": "Chưa kết nối được Ollama. Hãy mở Ollama rồi thử lại."})
            return
        self._json(200, {"bubbles": bubbles, "risk": level})


def main():
    global STARTUP_STATUS
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    STARTUP_STATUS = startup_status()
    if not SAFETY_PATH.exists():
        with SAFETY_PATH.open("w", encoding="utf-8") as stream:
            json.dump({"crisis_script": core.CRISIS_SCRIPT,
                       "high_risk_accent": core.HIGH_RISK_ACCENT,
                       "high_risk_plain": core.HIGH_RISK_PLAIN}, stream, ensure_ascii=False, indent=2)
    httpd = ThreadingHTTPServer((HOST, PORT), LocalHandler)
    url = "http://127.0.0.1:" + str(PORT)
    print("Bạn Bạn Chat đang chạy tại " + url)
    print(STARTUP_STATUS)
    print("Chỉ thiết bị này truy cập được. Nhấn Ctrl+C để dừng.")
    threading.Timer(0.7, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
