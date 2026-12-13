"""Deterministic OpenAI-compatible responses for an isolated deployment rehearsal."""

import argparse
from contextlib import suppress
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TITLE = "Deployment smoke test"
RESULT = "FABER_SMOKE_OK"
PAGE = "data:text/html,<title>Faber smoke</title><h1>Faber sandbox ready</h1>"
OPEN_PAGE = "Open the local Faber smoke page"
VERIFY_PAGE = "Confirm the deployment result"


def answer(messages: list[dict]) -> dict:
    latest = messages[-1]
    text = latest.get("content") or ""
    if "你现在正在根据用户的消息创建一个计划" in text:
        steps = [{"id": "1", "description": VERIFY_PAGE}]
        if "FABER_BROWSER_SMOKE" in text:
            steps = [{"id": "1", "description": OPEN_PAGE}, {"id": "2", "description": VERIFY_PAGE}]
        result = {"title": TITLE, "goal": TITLE, "message": "Checking deployment", "language": "en", "steps": steps}
    elif "你正在更新计划" in text:
        result = {"steps": []}
    elif "任务已完成，你需要将最终结果交付给用户" in text:
        result = {"message": RESULT, "attachments": []}
    elif f"你正在执行的任务：\n{OPEN_PAGE}" in text:
        return {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_smoke_browser", "type": "function", "function": {
                "name": "browser_navigate", "arguments": json.dumps({"url": PAGE}),
            },
        }]}
    elif "FABER_WAIT_SMOKE" in text and "确认继续" not in text:
        return {"role": "assistant", "content": None, "tool_calls": [{
            "id": "call_smoke_question", "type": "function", "function": {
                "name": "message_ask_user", "arguments": json.dumps({"text": "可以继续吗？"}),
            },
        }]}
    elif "你正在执行一个多步骤任务中的一部分" in text or latest["role"] == "tool":
        result = {"success": True, "result": "Step verified", "attachments": []}
    else:
        return {"role": "assistant", "content": "OK"}
    return {"role": "assistant", "content": json.dumps(result)}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path not in ("/v1/chat/completions", "/chat/completions"):
            self.send_error(404)
            return
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = request["messages"]
        latest = messages[-1].get("content") or ""
        message = answer(messages)
        if "FABER_TIMEOUT_SMOKE" in latest:
            time.sleep(15)
        elif "FABER_RECONNECT_SMOKE" in latest:
            time.sleep(2)
        else:
            time.sleep(0.35)
        body = json.dumps({
            "id": "chatcmpl-faber-smoke", "object": "chat.completion", "created": int(time.time()),
            "model": request["model"], "choices": [{
                "index": 0, "message": message,
                "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
            }],
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        with suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8310)
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        server.serve_forever()
