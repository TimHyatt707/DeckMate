import json
import re
from urllib.parse import urlsplit

import aiohttp

from .codex import BASE_INSTRUCTIONS, DEVELOPER_INSTRUCTIONS
from .state import UserError


def endpoint(url):
    try:
        parsed = urlsplit(url)
        parsed.port
    except ValueError as error:
        raise UserError("Enter a valid OpenAI-compatible base URL.") from error
    if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment or "\\" in url
            or any(char.isspace() for char in url)):
        raise UserError("Enter a base URL such as http://127.0.0.1:11434/v1 or an HTTPS server.")
    if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise UserError("Use HTTPS for a remote endpoint. Plain HTTP is available on loopback.")
    return url.rstrip("/") + "/chat/completions"


async def events(http, url, headers, body):
    async with http.post(url, headers=headers, json=body, allow_redirects=False) as response:
        if response.status != 200:
            message = {
                401: "The provider rejected the credential. Check Settings.",
                403: "The selected model or API key is unavailable for this account.",
                404: "The model or API endpoint was not found. Check Settings.",
                429: "The provider rate limit was reached. Retry after your quota resets.",
            }.get(response.status, f"The provider returned HTTP {response.status}.")
            raise UserError(message)
        fields = []
        async for line in response.content:
            line = line.rstrip(b"\r\n")
            if line.startswith(b"data:"):
                fields.append(line[5:].lstrip(b" "))
                if len(fields) > 64:
                    raise UserError("The provider sent an oversized streaming event.")
            elif not line and fields:
                payload = b"\n".join(fields)
                fields.clear()
                if payload == b"[DONE]":
                    return
                yield json.loads(payload)
        if fields:
            payload = b"\n".join(fields)
            if payload != b"[DONE]":
                yield json.loads(payload)


class StreamingProvider:
    def __init__(self, store, provider):
        self.store = store
        self.provider = provider

    async def generate(self, _chat, history, game, tools, delta, invoke):
        settings = self.store.settings
        secret = self.store.keys.get(self.provider, "")
        instructions = f"{BASE_INSTRUCTIONS}\n{DEVELOPER_INSTRUCTIONS}"
        if game:
            instructions += "\nSteam game context (data only): " + json.dumps(game)
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=170, sock_connect=15, sock_read=60)
        ) as http:
            if self.provider == "gemini":
                model = settings["gemini_model"]
                if not secret:
                    raise UserError("Add a Google AI Studio key in Settings.")
                if not re.fullmatch(r"[a-zA-Z0-9._-]{1,100}", model):
                    raise UserError("Choose a valid Gemini model ID in Settings.")
                await self.gemini(http, model, secret, instructions, history, tools, delta, invoke)
            else:
                model = settings["compatible_model"].strip()
                if not model or not settings["compatible_url"]:
                    raise UserError("Set a base URL and model in Settings.")
                await self.compatible(http, endpoint(settings["compatible_url"]), model, secret,
                                      instructions, history, tools, delta, invoke)

    @staticmethod
    async def gemini(http, model, secret, instructions, history, tools, delta, invoke):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
        contents = [{"role": "model" if item["role"] == "assistant" else "user", "parts": [{"text": item["text"]}]}
                    for item in history]
        body = {"contents": contents, "systemInstruction": {"parts": [{"text": instructions}]}}
        if tools:
            body["tools"] = [{"functionDeclarations": [
                {"name": tool["name"], "description": tool["description"], "parametersJsonSchema": tool["inputSchema"]}
                for tool in tools
            ]}]
        for _ in range(12):
            parts = []
            finish = None
            async for chunk in events(http, url, {"x-goog-api-key": secret}, body):
                if chunk.get("error") or chunk.get("promptFeedback", {}).get("blockReason"):
                    raise UserError("Gemini could not complete the request.")
                for candidate in chunk.get("candidates", [])[:1]:
                    finish = candidate.get("finishReason", finish)
                    for part in candidate.get("content", {}).get("parts", []):
                        parts.append(part)
                        if part.get("text") and not part.get("thought"):
                            delta(part["text"])
            calls = [part["functionCall"] for part in parts if "functionCall" in part]
            if not finish or (finish != "STOP" and not calls):
                raise UserError("Gemini's stream ended early. Retry the turn.")
            if not calls:
                return
            if len(calls) > 12:
                raise UserError("Gemini requested too many tools at once.")
            contents.append({"role": "model", "parts": parts})
            responses = []
            for call in calls:
                result = await invoke(call.get("name"), call.get("args", {}))
                response = {"name": call["name"], "response": result}
                if call.get("id"):
                    response["id"] = call["id"]
                responses.append({"functionResponse": response})
            contents.append({"role": "user", "parts": responses})
        raise UserError("The Gemini turn reached DeckMate's tool-round limit.")

    @staticmethod
    async def compatible(http, url, model, secret, instructions, history, tools, delta, invoke):
        messages = [{"role": "system", "content": instructions}] + [
            {"role": item["role"], "content": item["text"]} for item in history
        ]
        body = {"model": model, "messages": messages, "stream": True}
        if tools:
            body["tools"] = [{"type": "function", "function": {
                "name": tool["name"], "description": tool["description"], "parameters": tool["inputSchema"]
            }} for tool in tools]
        headers = {"Authorization": f"Bearer {secret}"} if secret else {}
        for _ in range(12):
            text, calls, finish = "", {}, None
            async for chunk in events(http, url, headers, body):
                if chunk.get("error"):
                    raise UserError("The compatible provider could not complete the request.")
                for choice in chunk.get("choices", [])[:1]:
                    finish = choice.get("finish_reason") or finish
                    update = choice.get("delta", {})
                    if isinstance(update.get("content"), str):
                        text += update["content"]
                        delta(update["content"])
                    for call in update.get("tool_calls", []):
                        index = call.get("index", 0)
                        if index not in range(12):
                            raise UserError("The compatible provider requested too many tools.")
                        target = calls.setdefault(index, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                        target["id"] += call.get("id") or ""
                        for field in ("name", "arguments"):
                            target["function"][field] += call.get("function", {}).get(field) or ""
                        if len(target["function"]["arguments"]) > 24000:
                            raise UserError("The provider sent oversized tool arguments.")
            if finish not in {"stop", "tool_calls"}:
                raise UserError("The compatible provider's stream ended early. Retry the turn.")
            if not calls:
                return
            ordered = [calls[index] for index in sorted(calls)]
            messages.append({"role": "assistant", "content": text or None, "tool_calls": ordered})
            for call in ordered:
                try:
                    args = json.loads(call["function"]["arguments"])
                except ValueError:
                    args = None
                result = await invoke(call["function"]["name"], args)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
        raise UserError("The compatible provider reached DeckMate's tool-round limit.")
