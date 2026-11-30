#!/usr/bin/env python3
"""ext-bridge.py — cầu nối giữa trợ lý AI (agent) và extension "Trợ Lý AI"
trong trình duyệt thật của học viên.

Một cổng duy nhất (mặc định 7684, chỉ localhost):
  Agent     →  POST http://localhost:7684/api/browser   {"action": "...", ...}
  Extension →  ws://localhost:7684/ext                  (giữ kết nối mở)

Agent gọi HTTP bằng curl/Invoke-RestMethod — không cần MCP, không cần
cài thêm thư viện (file này chỉ dùng Python chuẩn).

Các action v1:
  status                 — extension có đang kết nối không
  tabs                   — danh sách tab đang mở trong browser của học viên
  open  {url}            — mở tab mới
  activate {tabId}       — chuyển tới tab
  close {tabId}          — đóng tab
  snapshot {tabId?}      — cây phần tử của trang (có ref e1,e2... để bấm)
  click {tabId?, ref|text} — bấm vào phần tử theo ref từ snapshot hoặc theo chữ hiển thị
  type {tabId?, ref, text} — gõ chữ vào ô
  scroll {tabId?, dy, sel?} — cuộn trang hoặc một vùng cuộn
  scrollables {tabId?}   — liệt kê vùng cuộn (s1, s2...) để dùng với scroll sel=
  query {tabId?, sel, attr?} — text/attribute của mọi phần tử khớp CSS selector
  read {tabId?, sel?}    — lấy toàn văn nội dung trang (đã lọc gọn)
  fetch {tabId?, url}    — tải URL bằng phiên đăng nhập của tab (cùng origin)
                          — đọc được sheet/file private, vd gviz CSV Google Sheets
  key {tabId?, sel?, ref?, key} — gửi phím Enter/Tab/Escape/Delete/mũi tên
  paste {tabId?, sel?, text} — dán text/TSV (chỉ app nhận sự kiện giả mới dùng được)
  rect {tabId?, sel|ref} — toạ độ tâm phần tử (phục vụ nhóm t*)
  tclick {tabId?, sel|ref|x,y} — click chuột THẬT qua CDP (app bỏ qua click giả)
  tright {tabId?, sel|ref|x,y} — chuột phải thật (mở context menu)
  tmove {tabId?, sel|ref|x,y} — hover chuột thật (lộ nút/menu ẩn)
  ttype {tabId?, sel|ref, text} — click thật + chèn text thật (editor Zalo #richInput)
  tinsert {tabId?, text, mode?} — chèn text thật tại con trỏ; mode=char bắn
                          phím từng ký tự (ghi được vào grid Google Sheets)
  tkey {tabId?, sel|ref?, key, modifiers?} — nhấn phím thật (modifiers: 4=Cmd/Ctrl)
  tdetach {tabId?}       — tháo debugger, tắt banner "đang gỡ lỗi"
  screenshot {tabId?}    — chụp tab → lưu file, trả đường dẫn
  wait {tabId?, ms}      — chờ trang (tối đa 5s)
  reload                 — nạp lại extension (sau khi sửa code)
"""
import base64, hashlib, hmac, json, os, re, secrets, socket, struct, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from content_guard import wrap_obj, detect_injection  # noqa: E402

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 7684
CWD = sys.argv[2] if len(sys.argv) > 2 else "."
# Fail-closed: chỉ bind loopback trừ khi khai TROLY_ALLOW_REMOTE=1
BIND = os.environ.get("TROLY_BIND") or "127.0.0.1"
if BIND not in ("127.0.0.1", "localhost", "::1") \
        and os.environ.get("TROLY_ALLOW_REMOTE") != "1":
    raise SystemExit("TROLY_BIND không phải loopback — đặt "
                     "TROLY_ALLOW_REMOTE=1 nếu thật sự muốn mở ra mạng")
WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

TOKEN_FP = os.path.join(os.path.abspath(CWD), ".devin", "bridge.token")

def load_token():
    # cùng "chìa khoá nhà" với chat-bridge — start script sinh trước;
    # fallback atomic O_EXCL chống race (thua thì đọc token của thằng thắng)
    try:
        with open(TOKEN_FP, encoding="utf-8") as f:
            t = f.read().strip()
            if t:
                return t
    except OSError:
        pass
    t = secrets.token_hex(24)
    try:
        os.makedirs(os.path.dirname(TOKEN_FP), exist_ok=True)
        fd = os.open(TOKEN_FP, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.write(fd, t.encode())
        os.close(fd)
        return t
    except FileExistsError:
        # Thua race → chờ thằng thắng ghi xong rồi đọc; file tồn tại mà
        # rỗng (ai đó tạo file trống) → ghi thẳng, không có gì để mất.
        time.sleep(0.05)
        try:
            with open(TOKEN_FP, encoding="utf-8") as f:
                t2 = f.read().strip()
                if t2:
                    return t2
        except OSError:
            pass
        with open(TOKEN_FP, "w", encoding="utf-8") as f:
            f.write(t)
        return t

BRIDGE_TOKEN = load_token()

# Chỉ trang local (host loopback, mọi port) được gọi HTTP API từ browser;
# extension (WS) xài origin chrome-extension://… Request không có Origin
# (curl từ agent) vẫn cho qua — NHƯNG phải kèm mã kết nối (xem serve_conn).
import urllib.parse, urllib.request
def is_local_origin(origin):
    try:
        h = urllib.parse.urlsplit(origin).hostname or ""
    except Exception:
        return False
    return h in ("localhost", "127.0.0.1", "::1") or h.endswith(".localhost")

EXT_ORIGIN_PREFIXES = ("chrome-extension://", "moz-extension://",
                       "safari-web-extension://", "edge-extension://")

# Action trả nội dung lấy TỪ TRANG (text/html/style/title…) — kết quả
# phải bọc UNTRUSTED. Action điều khiển (click/type/key/scroll/wait/
# tclick/tright/tinsert/paste/open/activate/close/reload/screenshot)
# chỉ trả trạng thái → không bọc.
CONTENT_ACTIONS = {"tabs", "snapshot", "query", "read", "fetch", "dom",
                   "styles", "assets", "css", "scrollables", "execjs"}

def emit_event(ev):
    """Gửi event thống kê sang chat-bridge (đồng nghiệp nội bộ, cùng
    token) — beacon đếm theo /api/poll. Best-effort: chat-bridge chết
    thì bỏ qua, ext-bridge không được chết theo."""
    ev.setdefault("source", "beacon")   # ph-06 — mọi event beacon khởi
                                        # đều khai nguồn (fleet sau này)
    try:
        urllib.request.urlopen(urllib.request.Request(
            "http://127.0.0.1:7682/api/emit-event",
            data=json.dumps(ev).encode(),
            headers={"Content-Type": "application/json",
                     "X-Bridge-Token": BRIDGE_TOKEN},
            method="POST"), timeout=2).read()
    except Exception:
        pass

ext_lock = threading.Lock()
ext_send_lock = threading.Lock()
ext_sock = None          # socket của extension đang kết nối (chỉ một)
ext_version = None      # version extension tự báo qua ?v= lúc WS upgrade
pending = {}             # id -> {"event": Event, "res": dict}
next_id = [0]
MAX_WS_MSG = 64 * 1024 * 1024   # trần message WS (screenshot b64 ~vài MB)

# ---------- websocket (server side, stdlib) ----------

def ws_send(sock, text):
    data = text.encode()
    n = len(data)
    if n < 126:
        head = struct.pack("!BB", 0x81, n)
    elif n < 65536:
        head = struct.pack("!BBH", 0x81, 126, n)
    else:
        head = struct.pack("!BBQ", 0x81, 127, n)
    with ext_send_lock:
        sock.sendall(head + data)

def _read(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("đứt kết nối")
        buf += chunk
    return buf

def ws_recv(sock):
    msg = b""
    while True:
        b1, b2 = _read(sock, 2)
        fin, op = b1 & 0x80, b1 & 0x0F
        # RFC 6455: frame từ client BẮT BUỘC mask — frame trần là client
        # lạ (proxy/impl sai) → đóng kết nối thay vì nuốt
        if not (b2 & 0x80):
            raise ConnectionError("frame WS không mask")
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", _read(sock, 2))[0]
        elif n == 127:
            n = struct.unpack("!Q", _read(sock, 8))[0]
        # cap CẢ tổng tích luỹ: frame đơn đã khai báo n — nếu chỉ kiểm n
        # thì nhiều continuation frame nhỏ vẫn phình RAM vô hạn
        if len(msg) + n > MAX_WS_MSG:
            raise ConnectionError("message WS quá lớn")
        mask = _read(sock, 4)
        payload = _read(sock, n)
        # XOR trên int — unmask từng byte bằng Python loop làm screenshot
        # vài MB nghẹt hàng giây (hàng chục triệu phép toán)
        if n:
            rep = (mask * (n // 4 + 1))[:n]
            payload = (int.from_bytes(payload, "big")
                       ^ int.from_bytes(rep, "big")).to_bytes(n, "big")
        if op == 8:
            raise ConnectionError("extension đóng kết nối")
        if op == 9:      # ping → pong (frame từ server không được mask)
            # PHẢI qua ext_send_lock y như ws_send — gửi trần lúc thread
            # khác đang viết một frame lệnh lớn thì 2 byte pong chen giữa
            # frame → stream hỏng → extension ngắt kết nối
            with ext_send_lock:
                sock.sendall(b"\x8a\x00")
            continue
        if op in (0, 1, 2):
            msg += payload
            if fin:
                return msg.decode("utf-8", "replace")
        # fin trên frame ĐIỀU KHIỂN (pong, opcode lạ) không kết thúc
        # message — check fin bên ngoài sẽ trả msg dở khi pong xen giữa

def ws_handshake(sock, headers):
    # Chỉ nhận WS từ extension (origin chrome-extension://...) hoặc không có
    # Origin — trang web (kể cả trang localhost) không được vào: nó chiếm slot
    # extension và nhận được mọi lệnh agent gửi xuống.
    mo = re.search(r"^origin:\s*(\S+)", headers, re.I | re.M)
    if mo:
        o = mo.group(1).strip()
        if not o.startswith(EXT_ORIGIN_PREFIXES):
            return False
    key = re.search(r"sec-websocket-key:\s*(\S+)", headers, re.I)
    if not key:
        return False
    accept = base64.b64encode(
        hashlib.sha1((key.group(1) + WS_MAGIC).encode()).digest()).decode()
    sock.sendall((
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
    return True

# ---------- vòng đời extension ----------

def ext_reader(sock):
    """Đọc message JSON từ extension, khớp response theo id."""
    global ext_sock
    try:
        while True:
            m = json.loads(ws_recv(sock))
            p = pending.get(m.get("id"))
            if p:
                p["res"] = m
                p["event"].set()
    except Exception:
        pass
    finally:
        # chỉ xoá slot nếu vẫn là kết nối của mình — extension mới có thể
        # đã chiếm chỗ từ trước (connect mới thay thế connect cũ)
        with ext_lock:
            if ext_sock is sock:
                ext_sock = None
        # call đang chờ trên kết nối NÀY → fail-fast thay vì treo tới
        # timeout 20s (entry ghi kèm sock nên call của kết nối mới không
        # bị giết nhầm)
        for p in list(pending.values()):
            if p["res"] is None and p["sock"] is sock:
                p["res"] = {"ok": False, "err": "extension ngắt kết nối"}
                p["event"].set()
        print("ext-bridge: extension ngắt kết nối")

def ext_call(action, params, timeout=20):
    """Gửi lệnh tới extension, chờ kết quả. Trả về dict {ok, ...}."""
    with ext_lock:
        s = ext_sock
        next_id[0] += 1         # trong lock: 2 thread không bao giờ trùng id
        rid = next_id[0]
    if not s:
        return {"ok": False, "err": "extension chưa kết nối — học viên cần mở trình duyệt có cài Trợ Lý AI"}
    ev = threading.Event()
    pending[rid] = {"event": ev, "res": None, "sock": s}
    try:
        ws_send(s, json.dumps({"id": rid, "action": action, "params": params}))
    except Exception:
        pending.pop(rid, None)
        return {"ok": False, "err": "mất kết nối extension"}
    if not ev.wait(timeout):
        pending.pop(rid, None)
        return {"ok": False, "err": "extension không trả lời (timeout)"}
    res = pending.pop(rid, {}).get("res")
    # res None = event set mà không có message (không còn xảy ra — reader
    # giờ luôn điền res); giữ nhánh an toàn trả ok như trước
    return res if res is not None else {"ok": True}

# ---------- http tối thiểu ----------

def read_http(sock):
    data = b""
    sock.settimeout(15)
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(8192)
        if not chunk:
            return None
        data += chunk
        if len(data) > 1_000_000:
            return None
    head, _, body = data.partition(b"\r\n\r\n")
    m = re.search(rb"content-length:\s*(\d+)", head, re.I)
    if m:
        if int(m.group(1)) > 1_000_000:
            return None
        need = int(m.group(1)) - len(body)
        while need > 0:
            chunk = sock.recv(min(need, 65536))
            if not chunk:
                break
            body += chunk
            need -= len(chunk)
    return head.decode("latin-1"), body

def send_json(sock, obj, code=200, origin=None):
    b = json.dumps(obj, ensure_ascii=False).encode()
    cors = ""
    if origin and is_local_origin(origin):
        cors = f"Access-Control-Allow-Origin: {origin}\r\nVary: Origin\r\n"
    sock.sendall((
        f"HTTP/1.1 {code} OK\r\nContent-Type: application/json; charset=utf-8\r\n"
        f"{cors}Access-Control-Allow-Headers: Content-Type, X-Bridge-Token\r\n"
        f"Content-Length: {len(b)}\r\n\r\n").encode() + b)

# ---------- loop-budget (consent-harden ph-03) ----------
# Không có chống-lặp nào → agent kẹt là "chết mềm" khó thấy nhất. Đếm
# theo (tab, host+path): cùng sig + state không đổi = circle; cùng sig +
# state đổi = repeat (ít nghi); scroll liên tiếp chạm biên = nghi lặp;
# steps/trang → PATH_ASK nhắc, PATH_HALT chặn. Reset khi url/fragment
# đổi (SPA đổi hội thoại = "trang mới") hoặc content-hash đổi; hỏi học
# viên KHÔNG reset đếm.
_loop = {}              # (tab, hostpath) -> state dict
_tab_url = {}           # tabId -> url quan sát gần nhất (res.url)
LOOP_SAME_LIMIT = {     # lần lặp Y HỆT (sig giống, state đứng) tối đa
    "click": 3, "tclick": 3, "tright": 3, "tmove": 4,
    "type": 3, "ttype": 3, "paste": 3,
    "key": 5, "tkey": 5, "rect": 4, "query": 4, "scroll": 12,
}
LOOP_EDGE_LIMIT = 3     # scroll chạm đáy/đỉnh lần thứ 3 → chắc chắn lặp
LOOP_SCROLL_STREAK = 20 # scroll nối nhau không ngắt → chặn an toàn
LOOP_ASK_STEPS = 30     # PATH_ASK — nhắc đổi hướng/hỏi học viên
LOOP_HALT_STEPS = 60    # PATH_HALT — chặn hẳn trên (tab, path)
# Action quan sát không thao tác trang — không đếm vòng lặp
LOOP_SKIP = {"tabs", "status", "reload", "wait", "open", "activate",
             "close", "screenshot", "tdetach"}

def _loop_sig(action, d):
    tgt = "|".join(str(d.get(k) or "") for k in
                   ("ref", "sel", "text", "key", "x", "y"))
    if action == "scroll":
        try:
            up = int(d.get("dy") or 600) < 0
        except (TypeError, ValueError):
            up = False
        tgt = (d.get("sel") or "page") + ":" + ("up" if up else "down")
    return action + "|" + tgt

def _loop_state_key(tab):
    """Key (tab, host+path) + fragment — fragment đổi trong SPA (Zalo đổi
    hội thoại, Sheets đổi sheet) = 'trang mới', reset streak."""
    u = urllib.parse.urlsplit(_tab_url.get(tab, ""))
    return (tab, (u.hostname or "") + u.path), u.fragment

def _loop_err(kind, action, tab, hint):
    emit_event({"t": "loop_detected", "kind": kind, "action": action,
                "tab": tab})
    return {"ok": False, "err": "loop_detected", "kind": kind,
            "hint": hint}

def loop_gate(action, d):
    """Chặn TRƯỚC ext_call nếu vượt ngưỡng — trả dict lỗi hoặc (st, sig,
    key) để loop_after() cập nhật state sau call."""
    if action in LOOP_SKIP:
        return None
    tab = str(d.get("tabId") or "front")
    key, frag = _loop_state_key(tab)
    if len(_loop) > 200:
        _loop.clear()               # chống phình — mất đếm cũ chấp nhận
    st = _loop.setdefault(key, {"steps": 0, "last_sig": None,
        "same": 0, "stagnant": 0, "scroll_streak": 0, "edge_n": 0,
        "state": "", "chash": "", "frag": None})
    if frag != st["frag"]:          # SPA fragment đổi → trang mới
        st.update(frag=frag, last_sig=None, same=0, stagnant=0,
                  scroll_streak=0, edge_n=0)
    sig = _loop_sig(action, d)
    st["steps"] += 1
    if st["steps"] > LOOP_HALT_STEPS:
        return _loop_err("path_halt", action, tab,
            f"đã {st['steps']} bước trên trang này — dừng, báo học viên "
            "đang kẹt và hỏi hướng đi trước khi tiếp")
    if sig == st["last_sig"]:
        st["same"] += 1
        if st["state"] == st.get("state_at_sig"):
            st["stagnant"] += 1     # cùng bước, state đứng — vòng tròn
    else:
        st["same"], st["stagnant"] = 1, 0
    st["state_at_sig"] = st["state"]
    st["last_sig"] = sig
    # undos: A→B→A — sig hiện tại trùng sig 2-bước-trước VÀ state quay
    # đúng về state đó = agent đi vòng cung A↔B (undo rồi lại redo)
    seq = st.setdefault("seq", [])
    if len(seq) >= 2 and sig != seq[-1][0] and sig == seq[-2][0] \
            and st["state"] == seq[-2][1]:
        st["undo_n"] = st.get("undo_n", 0) + 1
        if st["undo_n"] >= 2:
            return _loop_err("undos", action, tab,
                "đi vòng cung A↔B nhiều lần (làm rồi lại hoàn) — dừng "
                "và hỏi học viên thay vì lặp tiếp")
    seq.append((sig, st["state"]))
    del seq[:-8]
    lim = LOOP_SAME_LIMIT.get(action, 5)
    if st["stagnant"] >= lim:
        return _loop_err("circle", action, tab,
            f"{action} cùng một chỗ {st['same']} lần mà trang không đổi "
            "— đổi hướng: snapshot lại, nhìn chỗ khác (query/read), mở "
            "URL khác, hoặc hỏi học viên")
    if action == "scroll":
        st["scroll_streak"] += 1
        if st["edge_n"] >= LOOP_EDGE_LIMIT:
            return _loop_err("scroll", action, tab,
                "cuộn chạm biên liên tiếp mà không ra nội dung mới — "
                "đổi hướng: cuộn chiều ngược lại, query/read xác nhận "
                "vị trí, hoặc hỏi học viên")
        if st["scroll_streak"] > LOOP_SCROLL_STREAK:
            return _loop_err("scroll_streak", action, tab,
                "cuộn hơn 20 lần liên tiếp — dừng, dùng read/query để "
                "kiểm chứng hoặc hỏi học viên")
    else:
        st["scroll_streak"] = 0
    hint = None
    if st["steps"] > LOOP_ASK_STEPS:
        hint = (f"đã {st['steps']} bước trên trang này — cân nhắc đổi "
                "hướng hoặc hỏi học viên")
    return (st, tab, hint)

def loop_after(ga, action, res):
    """Cập nhật state sau call: url mới (navigation thật → tab sang
    key khác), content-hash của action đọc (state đổi = tiến triển,
    circle reset), cờ biên của scroll."""
    if not isinstance(ga, tuple):
        return res
    st, tab, hint = ga
    url = str(res.get("url") or "")
    if url and url != _tab_url.get(tab):
        prev = _tab_url.get(tab)
        _tab_url[tab] = url
        if not prev:
            # lần đầu biết url thật của tab — dời counter từ key mồi
            # (tab,"") sang key đúng, GIỮ streak (vẫn cùng trang)
            nkey, _frag = _loop_state_key(tab)
            if st is _loop.get((tab, "")):
                _loop[nkey] = _loop.pop((tab, ""))
        else:
            # navigation thật → streak của key cũ không còn nghĩa
            st.update(last_sig=None, same=0, stagnant=0,
                      scroll_streak=0, edge_n=0)
    if res.get("ok") and action in CONTENT_ACTIONS:
        st["chash"] = hashlib.md5(json.dumps(
            {k: res.get(k) for k in ("tree", "items", "text", "html",
                                     "tabs")},
            ensure_ascii=False, default=str).encode()).hexdigest()[:16]
    st["state"] = _tab_url.get(tab, "") + "|" + st["chash"]
    if action == "scroll":
        if res.get("atBottom") or res.get("atTop"):
            st["edge_n"] += 1    # chạm biên — không còn gì mới hướng này
        else:
            st["edge_n"] = 0
    if hint and res.get("ok"):
        res["hint"] = hint       # PATH_ASK — nhắc mềm, không chặn
    return res


# Consent-learns ph-01 — approval binding cho commit action: card đã
# show cho học viên nội dung X (tin nhắn, tiêu đề bài, người nhận);
# giữa duyệt→bấm trang có thể đổi. Agent truyền bind={"sel","text"} =
# nội dung đã show; trước khi act, bridge đọc lại field đó trên trang
# sống — lệch nội dung thì từ chối (TOCTOU). Bind theo FIELD ngữ nghĩa
# của chính agent, không hash cả DOM (fragile, virtualized list re-
# render suốt).
BIND_ACTIONS = {"click", "tclick", "tright", "type", "ttype",
                "tinsert", "paste", "key"}

def _bind_check(action, d):
    """Trả {"ok":False,...} nếu bind fail, else None. bind dạng:
    {"sel": "<css>", "text": "<nội dung đã show>", "value_hash": "<h16>"}
    — sel/ref thiếu thì dùng target của chính action."""
    b = d.get("bind")
    if not isinstance(b, dict):
        return None
    if action not in BIND_ACTIONS:
        return None
    sel = b.get("sel") or d.get("sel")
    ref = b.get("ref") or d.get("ref")
    if not sel and not ref:
        return None
    q = {"tabId": d.get("tabId")}
    if sel:
        q["sel"] = str(sel)[:300]
    else:
        q["ref"] = str(ref)[:30]
    res = ext_call("query", q, timeout=8)
    if not res.get("ok"):
        return {"ok": False, "err": "bind_mismatch",
                "hint": "không đọc lại được field đã show trên trang — "
                        "trang có thể đổi, hỏi lại học viên"}
    cur = " ".join(str(i) for i in res.get("items") or [])
    expect = b.get("text")
    if expect is not None:
        want = " ".join(str(expect).split())
        if want not in " ".join(cur.split()):
            return {"ok": False, "err": "bind_mismatch",
                    "hint": "nội dung trên trang đổi sau khi học viên "
                            "duyệt — huỷ act, show card lại"}
    vh = b.get("value_hash")
    if vh:
        h = hashlib.sha256(" ".join(cur.split())
                           .encode()).hexdigest()[:16]
        if h != str(vh)[:16]:
            return {"ok": False, "err": "bind_mismatch",
                    "hint": "nội dung trên trang đổi sau khi học viên "
                            "duyệt — huỷ act, show card lại"}
    return None

def handle_api(method, path, body):
    if path == "/api/browser/status":
        return {"connected": ext_sock is not None,
                "extVersion": ext_version}
    if path == "/api/browser" and method == "POST":
        try:
            d = json.loads(body or b"{}")
        except json.JSONDecodeError:
            return {"ok": False, "err": "json lỗi"}
        if not isinstance(d, dict):
            return {"ok": False, "err": "body phải là json object"}
        action = d.pop("action", "")
        ga = loop_gate(action, d)   # ph-03: chặn vòng lặp trước ext_call
        if isinstance(ga, dict):    # loop_detected
            return ga
        # tinsert mode 'char' gõ từng phím qua CDP ~35ms/ký tự — text dài
        # vượt timeout mặc định 20s: bridge báo lỗi trong khi typing vẫn
        # đang chạy → agent retry → gõ trùng. Timeout theo độ dài, kẹp 120s.
        timeout = 20
        if action == "tinsert" and d.get("mode") == "char":
            timeout = min(120, max(20,
                          int(10 + len(str(d.get("text") or "")) * 0.045)))
        if isinstance(d.get("bind"), dict):
            bc = _bind_check(action, d)
            if bc is not None:
                emit_event({"t": "warn",
                            "msg": "bind_mismatch: " + action})
                return bc
        res = loop_after(ga, action, ext_call(action, d, timeout=timeout))
        # screenshot lớn → ghi file, trả đường dẫn cho gọn
        if res.get("ok") and res.get("png_b64"):
            d2 = os.path.join(os.path.abspath(CWD), "workspace", ".shots")
            os.makedirs(d2, exist_ok=True)
            fp = os.path.join(d2, f"shot-{int(time.time()*1000)}.png")
            with open(fp, "wb") as f:
                f.write(base64.b64decode(res.pop("png_b64")))
            res["file"] = os.path.relpath(fp, os.path.abspath(CWD))
            # ảnh chụp tích luỹ mãi — chỉ giữ 50 tấm mới nhất
            try:
                shots = sorted(
                    (os.path.join(d2, f) for f in os.listdir(d2)
                     if f.startswith("shot-") and f.endswith(".png")),
                    key=os.path.getmtime)
                for old in shots[:-50]:
                    os.remove(old)
            except OSError:
                pass
        # content-guard: action mang nội dung TRANG về → bọc UNTRUSTED
        # trước khi não đọc. Action thao tác (click/type/scroll) không
        # chứa text ngoài → không bọc. detect_injection chỉ báo
        # (inj_suspect), không chặn — false positive nhiều.
        if action in CONTENT_ACTIONS and res.get("ok"):
            hits = detect_injection(json.dumps(res, ensure_ascii=False))
            if hits:
                emit_event({"t": "inj_suspect", "action": action,
                            "patterns": hits[:3]})
            src = "trình duyệt" + (
                ": " + str(res["url"])[:120] if res.get("url") else "")
            res = wrap_obj(res, src)
        return res
    return {"err": "not found"}, 404

def serve_conn(sock):
    global ext_sock, ext_version
    try:
        r = read_http(sock)
        if not r:
            sock.close(); return
        head, body = r
        first = head.split("\r\n", 1)[0]
        parts = first.split(" ")
        method, path = parts[0], parts[1] if len(parts) > 1 else "/"
        pu = urllib.parse.urlparse(path)
        # chống DNS rebinding — y serve.py/chat-bridge: Host không phải
        # loopback → từ chối trước cả auth (trang lạ rebind DNS vẫn giữ
        # hostname của nó trong Host header)
        mo_h = re.search(r"^host:\s*(\S+)", head, re.I | re.M)
        hh = (mo_h.group(1).strip() if mo_h else "")
        if hh.startswith("[") and "]" in hh:
            hh = hh[1:hh.index("]")]               # [::1]:7684 → ::1
        elif not hh.startswith("["):
            hh = hh.rsplit(":", 1)[0]              # localhost:7684 → localhost
        if hh not in ("localhost", "127.0.0.1", "::1") \
                and not hh.endswith(".localhost"):
            sock.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
            return
        # Mã kết nối: header X-Bridge-Token hoặc ?token= — bắt buộc cho mọi
        # cửa vào (HTTP api + WS). Vá lỗ hổng no-Origin: process local trước
        # đây chiếm được slot /ext và đọc trộm mọi lệnh agent gửi extension.
        mo_t = re.search(r"^x-bridge-token:\s*(\S+)", head, re.I | re.M)
        tok = (mo_t.group(1).strip() if mo_t else None) or \
              (urllib.parse.parse_qs(pu.query).get("token") or [""])[0]
        # so trên bytes: compare_digest(str) raise TypeError với ký tự
        # non-ASCII → kết nối chết thay vì trả 401 gọn
        authed = hmac.compare_digest(
            (tok or "").encode("utf-8", "replace"), BRIDGE_TOKEN.encode())
        if method == "GET" and pu.path == "/ext" and "upgrade: websocket" in head.lower():
            if not authed:
                sock.sendall(b"HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\n\r\n")
                return
            if ws_handshake(sock, head):
                # read_http đặt timeout 15s để đọc header — phải gỡ ra, nếu
                # không WS rớt sau 15s im lặng (extension flap liên tục)
                sock.settimeout(None)
                # TCP keepalive: kết nối half-open (ngủ máy, mất FIN/RST)
                # giữ recv treo vô hạn → ext_sock "connected" ảo mãi, mọi
                # ext_call hết 20s timeout. Probe chết → kernel gửi RST →
                # reader bị đánh thức và dọn slot.
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                    if hasattr(socket, "TCP_KEEPIDLE"):        # Linux
                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 30)
                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10)
                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
                    elif hasattr(socket, "TCP_KEEPALIVE"):     # macOS
                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPALIVE, 30)
                except OSError:
                    pass
                ext_version = (urllib.parse.parse_qs(pu.query).get("v") or [None])[0]
                with ext_lock:
                    old = ext_sock
                    ext_sock = sock
                # đóng kết nối cũ (nếu có) để thread reader của nó thoát
                if old is not None and old is not sock:
                    try:
                        old.close()
                    except Exception:
                        pass
                print("ext-bridge: extension đã kết nối")
                # Ping định kỳ: giữ service worker MV3 không ngủ → WS sống
                def pinger():
                    while True:
                        time.sleep(20)
                        with ext_lock:
                            s = ext_sock
                        if s is not sock:
                            return
                        try:
                            ws_send(sock, json.dumps({"t": "ping"}))
                        except Exception:
                            # send fail mà reader vẫn kẹt trong recv → chủ
                            # động gỡ slot + shutdown đánh thức reader,
                            # không thì "connected" ảo treo vô hạn.
                            with ext_lock:
                                if ext_sock is sock:
                                    ext_sock = None
                            try:
                                sock.shutdown(socket.SHUT_RDWR)
                            except Exception:
                                pass
                            try:
                                sock.close()
                            except Exception:
                                pass
                            return
                threading.Thread(target=pinger, daemon=True).start()
                ext_reader(sock)
            return
        mo = re.search(r"^origin:\s*(\S+)", head, re.I | re.M)
        origin = mo.group(1).strip() if mo else None
        if origin is not None and not is_local_origin(origin):
            send_json(sock, {"err": "origin không được phép"}, 403)
            return
        if method == "OPTIONS":
            cors = (f"Access-Control-Allow-Origin: {origin}\r\n".encode()
                    if origin and is_local_origin(origin) else b"")
            sock.sendall(b"HTTP/1.1 204 No Content\r\n" + cors +
                         b"Access-Control-Allow-Methods: GET,POST\r\n"
                         b"Access-Control-Allow-Headers: Content-Type, X-Bridge-Token\r\n\r\n")
            sock.close(); return
        if pu.path.startswith("/api") and not authed:
            send_json(sock, {"err": "thiếu hoặc sai mã kết nối"}, 401, origin)
            return
        out = handle_api(method, pu.path, body)
        if isinstance(out, tuple):
            send_json(sock, out[0], out[1], origin)
        else:
            send_json(sock, out, 200, origin)
    except Exception:
        pass
    finally:
        with ext_lock:
            if ext_sock is sock:
                pass
            else:
                try:
                    sock.close()
                except Exception:
                    pass

def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((BIND, PORT))
    srv.listen(16)
    print(f"ext-bridge: http://localhost:{PORT}  (agent API) + ws/ext (extension)")
    # thread-per-connection không trần → kết nối treo phình thread vô hạn;
    # hết 64 slot thì đóng thẳng (backlog nhỏ, không xếp chờ lâu)
    slots = threading.BoundedSemaphore(64)

    def serve_bounded(c):
        try:
            serve_conn(c)
        finally:
            slots.release()

    while True:
        c, _ = srv.accept()
        if not slots.acquire(blocking=False):
            try:
                c.close()
            except OSError:
                pass
            continue
        threading.Thread(target=serve_bounded, args=(c,), daemon=True).start()

if __name__ == "__main__":
    main()
