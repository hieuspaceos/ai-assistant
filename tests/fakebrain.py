# fakebrain.py — não ACP giả (port tests/test-fakebrain.cs) để GATE
# retire-ps1 ph-01 không cần dotnet trên VM: chạy dưới python\python.exe
# bundled, được spawn dưới troly-agent qua agent_spawn ctypes.
# Trả "pong:<USERNAME>" — verify não thật sự chạy dưới troly-agent.
import os
import re
import sys

_idre = re.compile(r'"id"\s*:\s*(\d+)')


def w(s):
    sys.stdout.write(s + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    m = _idre.search(line)
    i = m.group(1) if m else "0"
    if '"initialize"' in line:
        w('{"jsonrpc":"2.0","id":%s,"result":{"protocolVersion":1}}' % i)
    elif '"session/new"' in line:
        w('{"jsonrpc":"2.0","id":%s,"result":{"sessionId":"s1"}}' % i)
    elif '"session/prompt"' in line:
        w('{"jsonrpc":"2.0","method":"session/update","params":'
          '{"sessionId":"s1","update":{"sessionUpdate":'
          '"agent_message_chunk","content":{"type":"text","text":"pong:%s"}}}}'
          % os.environ.get("USERNAME", "?"))
        w('{"jsonrpc":"2.0","id":%s,"result":{"stopReason":"end_turn"}}' % i)
