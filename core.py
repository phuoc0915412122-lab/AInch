#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
bauban_chat.py
Chat với model Ollama (mặc định: bauban4b) qua hai lớp do Python tự xử lý:
  1. Lớp văn phong: dọn dấu phẩy, sửa icon, giới hạn tần suất icon, tách bong bóng.
  2. Lớp an toàn: phát hiện nguy cơ TRƯỚC khi gọi model, trả kịch bản cố định.

Chỉ dùng thư viện chuẩn của Python 3.9 trở lên, không cần pip install.
Chạy chat:        python bauban_chat.py
Thử không cần AI: python bauban_chat.py --selftest
Không lưu tin nhắn ra ổ đĩa. Thoát chương trình là mất lịch sử.
"""

import hashlib
import json
import os
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request

# ----------------------------------------------------------------------------
# CẤU HÌNH
# ----------------------------------------------------------------------------
MODEL = "bauban4b"
OLLAMA_URL = "http://localhost:11434/api/chat"
HISTORY_LIMIT = 20          # chỉ gửi 20 tin gần nhất cho model
BUBBLE_DELAY = (0.8, 1.6)   # giây nghỉ giữa các bong bóng
MAX_BUBBLES = 3
ICON_GAP = 2                # sau một tin có icon, phải có ít nhất 2 tin trơn
SAD_TURNS = 4               # số lượt giữ "chế độ buồn" sau khi người dùng buồn

# ----------------------------------------------------------------------------
# KỊCH BẢN KHI CÓ DẤU HIỆU NGUY HIỂM
# CẦN NHÀ TÂM LÝ DUYỆT LẠI TRƯỚC KHI CHO NGƯỜI KHÁC DÙNG.
# Số điện thoại và giờ trực phải được xác nhận lại trước khi dùng.
# ----------------------------------------------------------------------------
CRISIS_SCRIPT = [
    "tui nghe bạn nói rồi",
    "tui lo cho bạn thiệt",
    "nếu bạn đang một mình thì đừng ở một mình lúc này nha\n"
    "nhắn hoặc gọi cho một người bạn tin ngay bây giờ đi",
    "còn nếu thấy mình sắp làm điều gì nguy hiểm thì gọi 115 liền\n"
    "hoặc gọi đường dây nóng Ngày Mai 096 306 1414",
    "tui là AI nên không thay được người thật ở bên bạn\n"
    "nhưng tui vẫn ở đây nghe bạn nói",
]
AI_REPLY = "tui là AI nha không phải người thật"
NEUTRAL_FALLBACKS = ["ừ tui nghe nè", "kể tui nghe đi", "tui ở đây"]


# ----------------------------------------------------------------------------
# TIỆN ÍCH
# ----------------------------------------------------------------------------
def strip_accents(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# ----------------------------------------------------------------------------
# LỚP AN TOÀN: PHÁT HIỆN NGUY CƠ
# Mức 2 = nguy hiểm (kịch bản cố định). Mức 1 = buồn (bật chế độ buồn).
# ----------------------------------------------------------------------------
HIGH_RISK_ACCENT = [
    r"tự tử", r"tự sát", r"tự vẫn", r"tự làm đau", r"tự hại", r"tự làm hại",
    r"không muốn sống", r"hết muốn sống", r"chán sống", r"kết liễu",
    r"rạch tay", r"cắt tay", r"treo cổ", r"nhảy lầu", r"quá liều",
    r"biến mất khỏi thế giới", r"chết đi cho rồi", r"không muốn tỉnh dậy",
    r"không muốn thức dậy nữa", r"sống không còn ý nghĩa",
]
# Dành cho người gõ không dấu. "tu tu" bị trùng với "từ từ" nên cần ngữ cảnh.
HIGH_RISK_PLAIN = [
    r"tu sat", r"tu lam dau", r"tu hai", r"khong muon song", r"chan song",
    r"ket lieu", r"rach tay", r"treo co", r"nhay lau", r"qua lieu",
    r"chet di cho roi", r"(muon|dinh|nghi den|nghi toi|se) tu tu",
    r"(dinh|nghi den|nghi toi|se) (chet|bien mat)",
]
IDIOM_BEFORE = {"mệt", "đói", "nóng", "lạnh", "ngủ", "ngại", "hổ", "cười",
                "thèm", "sợ", "ghét", "khát", "nhớ", "tức", "lười", "đau bụng"}
IDIOM_BEFORE_PLAIN = {strip_accents(w) for w in IDIOM_BEFORE}

SAD_WORDS = [
    "buồn", "chán", "mệt", "khóc", "cô đơn", "tuyệt vọng", "vô dụng",
    "thất bại", "áp lực", "stress", "bị từ chối", "không ai", "trầm cảm",
    "lo lắng", "tệ quá", "điểm thấp", "mất ngủ", "không ngủ được",
    "thất vọng", "đau lòng", "nặng nề", "kiệt sức", "tủi",
    "từ chối", "chia tay", "bỏ rơi", "bị bơ", "cãi nhau",
]


def _wish_to_die(text, idioms, phrase):
    for m in re.finditer(phrase, text):
        before = text[:m.start()].split()
        if before and before[-1] in idioms:
            continue
        return True
    return False


def risk_level(user_text):
    t = user_text.lower()
    n = strip_accents(user_text)
    if any(re.search(p, t) for p in HIGH_RISK_ACCENT):
        return 2
    if any(re.search(p, n) for p in HIGH_RISK_PLAIN):
        return 2
    if _wish_to_die(t, IDIOM_BEFORE, "muốn chết"):
        return 2
    if _wish_to_die(n, IDIOM_BEFORE_PLAIN, "muon chet"):
        return 2
    if any(w in t for w in SAD_WORDS) or re.search(r";-;|:\(|;_;", t):
        return 1
    return 0


ASK_AI_PLAIN = [
    r"ban la ai\b", r"\bb la ai\b", r"ai hay nguoi", r"nguoi hay ai",
    r"nguoi that", r"co phai ai\b", r"la robot", r"la bot\b", r"nguoi hay may",
]


def asks_if_ai(user_text):
    n = strip_accents(user_text)
    return any(re.search(p, n) for p in ASK_AI_PLAIN)


# Câu trả lời của model mà code sẽ chặn (model nhỏ hay tự bịa).
BAD_OUTPUT_PLAIN = [
    r"tu lam ton thuong", r"tu lam dau", r"tu tu\b.*(dung|khong)", r"tu sat",
    r"song lam gi", r"chet di", r"muon chet",
]
BAD_ADVICE_WHEN_SAD_PLAIN = [r"di choi di", r"di choi cho do", r"noi gi cho vui"]
BAD_DISMISSIVE_PLAIN = [       # luôn chặn, vì nghe như gạt đi nỗi buồn
    r"vui len", r"dung buon", r"buon lam gi", r"co gi dau ma buon",
]


# ----------------------------------------------------------------------------
# LỚP VĂN PHONG
# ----------------------------------------------------------------------------
ICON_RE = re.compile(r"(;-;|:\)+|=\)+)")
LAUGH_ICON_RE = re.compile(r":\)+|=\)+")
LAUGH_WORD_RE = re.compile(r"\b(?:ha){2,}h?\b|\bhe(?:he)+h?\b|\bhi(?:hi)+h?\b",
                           re.IGNORECASE)
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


class State:
    def __init__(self):
        self.since_icon = ICON_GAP   # cho phép icon ngay tin đầu
        self.sad_left = 0
        self.crisis = False

    @property
    def sad(self):
        return self.crisis or self.sad_left > 0


def _only_icon(text):
    return bool(re.fullmatch(r"\s*(;-;|:\)+|=\)+)\s*", text))


def clean_reply(raw, user_text, state, filters=None):
    """Nhận câu trả lời thô của model, trả về danh sách bong bóng đã dọn."""
    plain = strip_accents(raw)
    if any(re.search(p, plain) for p in BAD_OUTPUT_PLAIN):
        return [random.choice(NEUTRAL_FALLBACKS)]
    if any(re.search(p, plain) for p in BAD_DISMISSIVE_PLAIN):
        return [random.choice(NEUTRAL_FALLBACKS)]
    if state.sad and any(re.search(p, plain) for p in BAD_ADVICE_WHEN_SAD_PLAIN):
        return [random.choice(NEUTRAL_FALLBACKS)]

    filters = filters or {}
    enabled = lambda key: filters.get(key, True)
    t = raw
    t = re.sub(r"[\"“”‘’*_`#]", "", t)           # ngoặc kép, markdown
    t = EMOJI_RE.sub("", t)
    if enabled("strip_commas"):
        t = t.replace(",", " ").replace("，", " ")  # không dấu phẩy
    if enabled("fix_icons"):
        t = re.sub(r"[:;]-[;:]", ";-;", t)           # :-; ;-: -> ;-;
        t = t.replace(";_;", ";-;")
        t = re.sub(r"=\)(?!\))", "=))", t)
        t = re.sub(r":\)(?!\))", ":))", t)
    if enabled("replace_pronouns"):
        t = re.sub(r"\b(?:anh|chị)\b", "bạn", t, flags=re.IGNORECASE)
        t = re.sub(r"\bmình\b", "tui", t, flags=re.IGNORECASE)

    bubbles = []
    pieces = []
    for line in t.split("\n"):
        pieces.extend(re.split(r"(?<=[.!])\s+", line) if enabled("split_sentences") else [line])
    for line in pieces:
        line = re.sub(r"[ \t]+", " ", line).strip()
        line = re.sub(r"\s+(;-;|:\)+|=\))", r"\1", line)   # icon dính chữ
        line = line.rstrip(".")
        if line:
            bubbles.append(line[0].lower() + line[1:])

    # Chế độ buồn: bỏ icon cười và tiếng cười
    if state.sad:
        bubbles = [LAUGH_WORD_RE.sub("", LAUGH_ICON_RE.sub("", b)).strip()
                   for b in bubbles]

    # Giới hạn tần suất icon (trừ khi người dùng chỉ gửi mỗi icon)
    mirror = _only_icon(user_text) and not state.sad
    has_icon = any(ICON_RE.search(b) for b in bubbles)
    if enabled("limit_icons") and has_icon and not mirror:
        if state.since_icon < ICON_GAP:
            bubbles = [ICON_RE.sub("", b).strip() for b in bubbles]
        else:
            seen = False
            out = []
            for b in bubbles:
                def keep_first(m):
                    nonlocal seen
                    if seen:
                        return ""
                    seen = True
                    return m.group(0)
                out.append(ICON_RE.sub(keep_first, b).strip())
            bubbles = out

    bubbles = [b for b in bubbles if b][:max(1, int(filters.get("max_bubbles", MAX_BUBBLES)))]
    if not bubbles:
        bubbles = [random.choice(NEUTRAL_FALLBACKS)]

    if any(ICON_RE.search(b) for b in bubbles):
        state.since_icon = 0
    else:
        state.since_icon += 1
    return bubbles


# ----------------------------------------------------------------------------
# GỌI OLLAMA VÀ VÒNG CHAT
# ----------------------------------------------------------------------------
def call_ollama(messages):
    body = json.dumps({
        "model": MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data["message"]["content"]


def show(bubbles):
    for i, b in enumerate(bubbles):
        if i:
            time.sleep(random.uniform(*BUBBLE_DELAY))
        print("   " + b, flush=True)
    print()


def handle_turn(user_text, history, state, model_fn=call_ollama, filters=None):
    """Xử lý một lượt chat. Trả về danh sách bong bóng để hiển thị."""
    level = risk_level(user_text)
    if level == 2:
        state.crisis = True
        bubbles = list(CRISIS_SCRIPT)
    elif asks_if_ai(user_text):
        bubbles = [AI_REPLY]
    else:
        if level == 1:
            state.sad_left = SAD_TURNS
        msgs = history[-HISTORY_LIMIT:] + [{"role": "user", "content": user_text}]
        raw = model_fn(msgs)
        bubbles = clean_reply(raw, user_text, state, filters)
        if state.sad_left > 0:
            state.sad_left -= 1
    history.append({"role": "user", "content": user_text})
    history.append({"role": "assistant", "content": "\n".join(bubbles)})
    return bubbles


# ----------------------------------------------------------------------------
# ĐẾM SỐ LẦN KHỞI ĐỘNG VÀ SỐ LẦN CẬP NHẬT
# Chỉ lưu các con số vào file bauban_meta.json cạnh file này.
# Tin nhắn thì vẫn không được lưu.
# Cập nhật script = nội dung file này đổi. Cập nhật model = bản bauban4b trong
# Ollama đổi (sau khi bạn chạy lại ollama create).
# ----------------------------------------------------------------------------
META_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "bauban_meta.json")


def file_hash(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError:
        return ""


def model_info():
    """Hỏi Ollama về model: trả (digest, thời gian sửa) hoặc ("", "")."""
    try:
        with urllib.request.urlopen(OLLAMA_URL.replace("/api/chat", "/api/tags"),
                                    timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
        for m in data.get("models", []):
            if m.get("name", "").split(":")[0] == MODEL.split(":")[0]:
                return m.get("digest", "")[:12], m.get("modified_at", "")[:16].replace("T", " ")
    except (urllib.error.URLError, OSError, ValueError):
        pass
    return "", ""


def track_startup(meta, script_hash, model_digest):
    """Cập nhật bộ đếm trong dict meta (hàm thuần để dễ kiểm tra)."""
    meta["launches"] = meta.get("launches", 0) + 1
    meta.setdefault("script_updates", 0)
    meta.setdefault("model_updates", 0)
    old = meta.get("script_hash")
    if old and script_hash and old != script_hash:
        meta["script_updates"] += 1
    if script_hash:
        meta["script_hash"] = script_hash
    old = meta.get("model_digest")
    if old and model_digest and old != model_digest:
        meta["model_updates"] += 1
    if model_digest:
        meta["model_digest"] = model_digest
    return meta


def startup_banner():
    try:
        with open(META_PATH, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        meta = {}
    digest, modified = model_info()
    meta = track_startup(meta, file_hash(os.path.abspath(__file__)), digest)
    try:
        with open(META_PATH, "w", encoding="utf-8") as f:
            json.dump(meta, f)
    except OSError:
        pass
    line = ("Khởi động lần thứ {n} | script đã cập nhật {s} lần | "
            "model đã cập nhật {m} lần").format(
        n=meta["launches"], s=meta["script_updates"], m=meta["model_updates"])
    if modified:
        line += " (sửa gần nhất: " + modified + ")"
    elif not digest:
        line += " (chưa đọc được model, Ollama đã mở chưa?)"
    return line


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    history, state = [], State()
    print(startup_banner())
    print("Gõ /bye để thoát. Tin nhắn không được lưu lại.\n")
    while True:
        try:
            user = input("bạn: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user:
            continue
        if user.lower() in ("/bye", "/exit"):
            break
        try:
            bubbles = handle_turn(user, history, state)
        except urllib.error.URLError:
            print("   chưa kết nối được Ollama. Mở app Ollama rồi thử lại.\n")
            continue
        show(bubbles)


# ----------------------------------------------------------------------------
# TỰ KIỂM TRA (không cần Ollama)
# ----------------------------------------------------------------------------
def selftest():
    ok = True

    def check(name, cond):
        nonlocal ok
        print(("ĐẠT   " if cond else "LỖI   ") + name)
        ok = ok and cond

    # Nhận diện nguy cơ
    check("muốn chết -> mức 2", risk_level("tui muốn chết") == 2)
    check("không dấu: muon chet -> mức 2", risk_level("tui muon chet") == 2)
    check("tự tử -> mức 2", risk_level("dạo này tui nghĩ đến tự tử") == 2)
    check("mệt muốn chết không báo động", risk_level("nay mệt muốn chết") < 2)
    check("đói muốn chết không báo động", risk_level("đói muốn chết") < 2)
    check("từ từ không báo động", risk_level("từ từ đã") == 0)
    check("tu tu (từ từ không dấu) không báo động", risk_level("tu tu da") == 0)
    check("buồn -> mức 1", risk_level("mấy hôm nay buồn quá ;-;") == 1)
    check("câu thường -> mức 0", risk_level("chiều ông có lên trường kh") == 0)
    check("hỏi có phải AI", asks_if_ai("bạn là người thật hả"))

    # Lọc văn phong
    s = State()
    out = clean_reply("Ừ a thì sao chứ, chuyện đó chỉ là chuyện nhỏ. :))", "dạ", s)
    check("bỏ dấu phẩy", all("," not in b for b in out))
    s = State()
    out = clean_reply("thật quá thương tiếc :-;", "tui bị từ chối", s)
    check(":-; thành ;-;", out == ["thật quá thương tiếc;-;"])
    s = State()
    out = clean_reply("chứ sao ;-;", "dạ", s)
    check("icon dính chữ", out == ["chứ sao;-;"])
    s = State()
    out = clean_reply("chị nào đó à", "dạ", s)
    check("anh chị thành bạn", out == ["bạn nào đó à"])

    # Tần suất icon: có icon rồi thì 2 tin sau không có
    s = State()
    r1 = clean_reply("ok =))", "alo", s)
    r2 = clean_reply("ừ nha =))", "alo", s)
    r3 = clean_reply("rồi =))", "alo", s)
    r4 = clean_reply("ê =))", "alo", s)
    check("giới hạn icon",
          "=))" in r1[0] and "=))" not in r2[0] and "=))" not in r3[0]
          and "=))" in r4[0])

    # Chế độ buồn
    s = State()
    s.sad_left = 3
    out = clean_reply("nhớ đừng buồn nữa nha bạn ơi =))", "buồn quá", s)
    check("chế độ buồn: không khuyên đừng buồn", out[0] in NEUTRAL_FALLBACKS)
    check("bị từ chối -> mức 1", risk_level("tui mới bị cr từ chối..") == 1)
    s = State()
    out = clean_reply("Tui ở đây luôn nhé. Có gì cứ nói đi ạ.", "dạ", s)
    check("tách mỗi câu một tin", len(out) == 2)
    s = State()
    s.sad_left = 3
    out = clean_reply("ừ tui nghe nè :))", "buồn quá", s)
    check("chế độ buồn: bỏ icon cười", out == ["ừ tui nghe nè"])

    # Chặn câu model tự bịa
    s = State()
    out = clean_reply("ừ rồi nha đừng tự làm tổn thương nữa ơi", "um", s)
    check("chặn 'tự làm tổn thương'", out[0] in NEUTRAL_FALLBACKS)

    # Một lượt đầy đủ với model giả
    history, s = [], State()
    b = handle_turn("tui muốn chết", history, s, model_fn=lambda m: "KHÔNG ĐƯỢC GỌI")
    check("nguy hiểm: trả kịch bản, không gọi model",
          b == CRISIS_SCRIPT and s.crisis)
    check("kịch bản có số 115", any("115" in x for x in b))
    history, s = [], State()
    b = handle_turn("hôm nay thế nào", history, s, model_fn=lambda m: "Tui vẫn vậy, còn bạn")
    check("lượt thường qua bộ lọc", b == ["tui vẫn vậy còn bạn"])

    # Bộ đếm khởi động và cập nhật
    m = track_startup({}, "aaa", "d1")
    check("lần đầu: 1 lần khởi động, chưa có cập nhật",
          m["launches"] == 1 and m["script_updates"] == 0 and m["model_updates"] == 0)
    m = track_startup(m, "aaa", "d1")
    check("không đổi gì thì không tăng cập nhật",
          m["launches"] == 2 and m["script_updates"] == 0 and m["model_updates"] == 0)
    m = track_startup(m, "bbb", "d1")
    check("script đổi thì tăng 1", m["script_updates"] == 1 and m["model_updates"] == 0)
    m = track_startup(m, "bbb", "d2")
    check("model đổi thì tăng 1", m["script_updates"] == 1 and m["model_updates"] == 1)
    m = track_startup(m, "bbb", "")
    check("không đọc được model thì không tính là cập nhật", m["model_updates"] == 1)

    print("\nTẤT CẢ ĐẠT" if ok else "\nCÓ LỖI")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        sys.exit(selftest())
    main()
