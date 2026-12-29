"""Subprocess test fixture for App Server request and notification ordering."""
import json
import sys


def emit(**values):
    print(json.dumps(values), flush=True)


for line in sys.stdin:
    event = json.loads(line)
    method, key = event.get("method"), event.get("id")
    params = event.get("params", {})
    if method == "initialize":
        assert params["capabilities"]["experimentalApi"]
        emit(id=key, result={"userAgent": "test"})
    elif method == "account/read":
        emit(id=key, result={"account": {"type": "chatgpt", "planType": "plus"}})
    elif method == "thread/start":
        assert params["ephemeral"] and params["isolatedDynamicTools"]
        assert params["sandbox"] == "read-only" and params["approvalPolicy"] == "never"
        assert not params["environments"]
        emit(id=key, result={"thread": {"id": "thread"}, "sandbox": {"type": "readOnly"},
                             "isolatedDynamicTools": "--unsafe" not in sys.argv})
    elif method == "turn/start":
        emit(id=key, result={"turn": {"id": "turn"}})
        emit(method="item/agentMessage/delta", params={"threadId": "thread", "turnId": "turn", "itemId": "a", "delta": "Hello "})
        emit(id="tool", method="item/tool/call", params={
            "threadId": "thread", "turnId": "turn", "tool": "device_status", "arguments": {},
        })
    elif key == "tool":
        assert event["result"]["success"]
        emit(method="item/agentMessage/delta", params={"threadId": "thread", "turnId": "turn", "itemId": "a", "delta": "Deck"})
        emit(method="turn/completed", params={"threadId": "thread", "turn": {"id": "turn", "status": "completed"}})
    elif method == "turn/interrupt":
        emit(id=key, result={})
    elif method == "account/login/start":
        assert params["type"] == "chatgptDeviceCode"
        emit(id=key, result={"type": "chatgptDeviceCode", "loginId": "device", "userCode": "TEST-CODE",
                             "verificationUrl": "https://auth.openai.com/codex/device"})
    elif method == "account/logout":
        emit(id=key, result={})
