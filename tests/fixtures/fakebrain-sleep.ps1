# fakebrain-sleep.ps1 — não ACP giả "treo giữa lượt" cho test watchdog
# (audit-7 ph-06, tests/test-ps1-behavior.py). Trả initialize +
# session/new đủ để bridge sẵn sàng, rồi IM LẶNG với session/prompt —
# bridge phải tự gỡ lượt kẹt sau TROLY_TURN_TIMEOUT.
while (($l = [Console]::In.ReadLine()) -ne $null) {
    $id = "0"
    if ($l -match '"id"\s*:\s*(\d+)') { $id = $Matches[1] }
    if ($l.Contains('"initialize"')) {
        [Console]::Out.WriteLine('{"jsonrpc":"2.0","id":' + $id + ',"result":{"protocolVersion":1}}')
        [Console]::Out.Flush()
    } elseif ($l.Contains('"session/new"')) {
        [Console]::Out.WriteLine('{"jsonrpc":"2.0","id":' + $id + ',"result":{"sessionId":"s1"}}')
        [Console]::Out.Flush()
    }
    # session/prompt: KHÔNG trả lời — giả lập não treo giữa lượt.
}
