"""Discord, Telegram, and generic webhook gateways for 24/7 remote cloud/VPS communication."""

import asyncio
import json
from typing import Awaitable, Callable, Dict, List, Optional, Any
import httpx

from onyx.config import ChannelsConfig


MessageHandler = Callable[[str], Awaitable[str]]


def split_message(text: str, limit: int = 1900) -> List[str]:
    """Split long replies into chunks that fit channel message size limits."""
    if len(text) <= limit:
        return [text]
    chunks: List[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= limit:
            chunks.append(remaining)
            break
        split_at = remaining.rfind("\n", 0, limit)
        if split_at <= 0:
            split_at = limit
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    return [c for c in chunks if c]


class DiscordWebhookNotifier:
    """Sends outbound ONYX alerts and stage summaries to a Discord webhook URL."""

    def __init__(self, webhook_url: str, timeout: float = 15.0):
        self.webhook_url = webhook_url
        self.timeout = timeout

    async def send(self, content: str, username: str = "ONYX") -> bool:
        if not self.webhook_url:
            return False
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for chunk in split_message(content, limit=1900):
                res = await client.post(
                    self.webhook_url,
                    json={"username": username, "content": chunk},
                )
                if res.status_code >= 400:
                    return False
        return True


class DiscordBotClient:
    """Resilient 24/7 Discord Gateway v10 WebSocket + REST bot client."""

    REST_BASE = "https://discord.com/api/v10"
    GATEWAY_URL = "wss://gateway.discord.gg/?v=10&encoding=json"
    # GUILDS (1) | GUILD_MESSAGES (512) | DIRECT_MESSAGES (4096) | MESSAGE_CONTENT (32768)
    INTENTS = 1 | 512 | 4096 | 32768

    def __init__(
        self,
        bot_token: str,
        handler: MessageHandler,
        command_prefix: str = "!onyx",
        allowed_channel_ids: Optional[List[str]] = None,
        allowed_user_ids: Optional[List[str]] = None,
    ):
        self.bot_token = bot_token
        self.handler = handler
        self.command_prefix = command_prefix
        self.allowed_channel_ids = set(allowed_channel_ids or [])
        self.allowed_user_ids = set(allowed_user_ids or [])
        self.bot_user_id: Optional[str] = None
        self._running = False
        self._seq: Optional[int] = None
        self.connected = False
        self.reconnect_count = 0
        self.messages_processed = 0
        self.last_error: Optional[str] = None
        self._inflight: set[asyncio.Task] = set()

    def extract_prompt(self, payload: Dict[str, Any]) -> Optional[str]:
        """Return cleaned prompt if the Discord message is authorized and addressed to ONYX."""
        author = payload.get("author", {})
        if author.get("bot"):
            return None

        user_id = str(author.get("id", ""))
        channel_id = str(payload.get("channel_id", ""))

        if self.allowed_user_ids and user_id not in self.allowed_user_ids:
            return None
        if self.allowed_channel_ids and channel_id not in self.allowed_channel_ids:
            return None

        content = (payload.get("content") or "").strip()
        if not content:
            return None

        is_dm = payload.get("guild_id") is None
        mentioned = bool(
            self.bot_user_id
            and (f"<@{self.bot_user_id}>" in content or f"<@!{self.bot_user_id}>" in content)
        )
        has_prefix = bool(self.command_prefix and content.lower().startswith(self.command_prefix.lower()))

        if not (is_dm or mentioned or has_prefix or self.allowed_channel_ids):
            return None

        if has_prefix:
            content = content[len(self.command_prefix):].strip()
        if self.bot_user_id:
            content = content.replace(f"<@{self.bot_user_id}>", "").replace(f"<@!{self.bot_user_id}>", "").strip()

        return content or None

    async def send_channel_message(self, channel_id: str, content: str) -> None:
        headers = {"Authorization": f"Bot {self.bot_token}"}
        async with httpx.AsyncClient(timeout=15.0) as client:
            for chunk in split_message(content, limit=1900):
                await client.post(
                    f"{self.REST_BASE}/channels/{channel_id}/messages",
                    headers=headers,
                    json={"content": chunk},
                )

    async def _handle_message_async(self, channel_id: str, prompt: str) -> None:
        try:
            reply = await self.handler(prompt)
            self.messages_processed += 1
        except Exception as exc:
            reply = f"ERROR: {exc}"
            self.last_error = str(exc)
        try:
            await self.send_channel_message(channel_id, reply)
        except Exception as exc:
            self.last_error = str(exc)

    async def _heartbeat_loop(self, ws: Any, interval_sec: float) -> None:
        while self._running:
            await asyncio.sleep(interval_sec)
            await ws.send(json.dumps({"op": 1, "d": self._seq}))

    async def run(self) -> None:
        import websockets

        self._running = True
        backoff = 5
        while self._running:
            hb_task: Optional[asyncio.Task] = None
            try:
                async with websockets.connect(self.GATEWAY_URL, max_size=4 * 1024 * 1024) as ws:
                    hello = json.loads(await ws.recv())
                    interval = hello.get("d", {}).get("heartbeat_interval", 41250) / 1000.0
                    hb_task = asyncio.create_task(self._heartbeat_loop(ws, interval))

                    await ws.send(
                        json.dumps(
                            {
                                "op": 2,
                                "d": {
                                    "token": self.bot_token,
                                    "intents": self.INTENTS,
                                    "properties": {"os": "linux", "browser": "onyx", "device": "onyx"},
                                },
                            }
                        )
                    )
                    backoff = 5

                    async for raw in ws:
                        if not self._running:
                            break
                        event = json.loads(raw)
                        if event.get("s") is not None:
                            self._seq = event["s"]
                        if event.get("t") == "READY":
                            self.bot_user_id = str(event["d"]["user"]["id"])
                            self.connected = True
                        elif event.get("t") == "MESSAGE_CREATE":
                            prompt = self.extract_prompt(event["d"])
                            if prompt:
                                channel_id = str(event["d"]["channel_id"])
                                t = asyncio.create_task(self._handle_message_async(channel_id, prompt))
                                self._inflight.add(t)
                                t.add_done_callback(self._inflight.discard)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.connected = False
                self.reconnect_count += 1
                self.last_error = str(exc)
                await asyncio.sleep(backoff)
                backoff = min(60, backoff * 2)
            finally:
                self.connected = False
                if hb_task:
                    hb_task.cancel()

    def stop(self) -> None:
        self._running = False
        for t in list(self._inflight):
            t.cancel()


class TelegramBotClient:
    """Resilient 24/7 Telegram Bot API long-polling client."""

    def __init__(
        self,
        bot_token: str,
        handler: MessageHandler,
        allowed_chat_ids: Optional[List[str]] = None,
    ):
        self.bot_token = bot_token
        self.handler = handler
        self.allowed_chat_ids = set(allowed_chat_ids or [])
        self.api_base = f"https://api.telegram.org/bot{bot_token}"
        self._running = False
        self._offset = 0
        self.connected = False
        self.reconnect_count = 0
        self.messages_processed = 0
        self.last_error: Optional[str] = None
        self._inflight: set[asyncio.Task] = set()

    async def send_message(self, chat_id: str, text: str) -> None:
        async with httpx.AsyncClient(timeout=15.0) as client:
            for chunk in split_message(text, limit=4000):
                await client.post(
                    f"{self.api_base}/sendMessage",
                    json={"chat_id": chat_id, "text": chunk},
                )

    async def _handle_message_async(self, chat_id: str, text: str) -> None:
        try:
            reply = await self.handler(text)
            self.messages_processed += 1
        except Exception as exc:
            reply = f"ERROR: {exc}"
            self.last_error = str(exc)
        try:
            await self.send_message(chat_id, reply)
        except Exception as exc:
            self.last_error = str(exc)

    async def run(self) -> None:
        self._running = True
        backoff = 5
        async with httpx.AsyncClient(timeout=35.0) as client:
            while self._running:
                try:
                    res = await client.get(
                        f"{self.api_base}/getUpdates",
                        params={"offset": self._offset, "timeout": 25},
                    )
                    if res.status_code != 200:
                        self.connected = False
                        self.last_error = f"HTTP {res.status_code}"
                        await asyncio.sleep(backoff)
                        backoff = min(60, backoff * 2)
                        continue
                    self.connected = True
                    backoff = 5
                    for update in res.json().get("result", []):
                        self._offset = max(self._offset, update["update_id"] + 1)
                        msg = update.get("message") or {}
                        chat_id = str(msg.get("chat", {}).get("id", ""))
                        text = (msg.get("text") or "").strip()
                        if not chat_id or not text:
                            continue
                        if self.allowed_chat_ids and chat_id not in self.allowed_chat_ids:
                            continue
                        t = asyncio.create_task(self._handle_message_async(chat_id, text))
                        self._inflight.add(t)
                        t.add_done_callback(self._inflight.discard)
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    self.connected = False
                    self.reconnect_count += 1
                    self.last_error = str(exc)
                    await asyncio.sleep(backoff)
                    backoff = min(60, backoff * 2)

    def stop(self) -> None:
        self._running = False
        self.connected = False
        for t in list(self._inflight):
            t.cancel()


class ChannelManager:
    """Coordinates all configured 24/7 cloud/VPS communication channels for ONYX."""

    def __init__(self, config: ChannelsConfig, handler: MessageHandler):
        self.config = config
        self.handler = handler
        self.discord_bot: Optional[DiscordBotClient] = None
        self.telegram_bot: Optional[TelegramBotClient] = None
        self.discord_webhook = (
            DiscordWebhookNotifier(config.discord_webhook_url)
            if config.discord_webhook_url
            else None
        )
        self._tasks: List[asyncio.Task] = []

    async def start_all(self) -> None:
        """Start enabled background channel listeners."""
        if self.config.discord_enabled and self.config.discord_bot_token:
            self.discord_bot = DiscordBotClient(
                bot_token=self.config.discord_bot_token,
                handler=self.handler,
                command_prefix=self.config.discord_command_prefix,
                allowed_channel_ids=self.config.discord_allowed_channel_ids,
                allowed_user_ids=self.config.discord_allowed_user_ids,
            )
            self._tasks.append(asyncio.create_task(self.discord_bot.run()))

        if self.config.telegram_enabled and self.config.telegram_bot_token:
            self.telegram_bot = TelegramBotClient(
                bot_token=self.config.telegram_bot_token,
                handler=self.handler,
                allowed_chat_ids=self.config.telegram_allowed_chat_ids,
            )
            self._tasks.append(asyncio.create_task(self.telegram_bot.run()))

    async def stop_all(self) -> None:
        """Gracefully stop background channel listeners."""
        if self.discord_bot:
            self.discord_bot.stop()
        if self.telegram_bot:
            self.telegram_bot.stop()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    async def notify(self, message: str) -> Dict[str, bool]:
        """Push an outbound notification to configured webhooks (Discord / generic)."""
        results: Dict[str, bool] = {}
        if self.discord_webhook:
            results["discord_webhook"] = await self.discord_webhook.send(message)
        if self.config.outbound_webhook_url:
            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(
                    self.config.outbound_webhook_url,
                    json={"source": "onyx", "message": message, "text": message},
                )
                results["outbound_webhook"] = res.status_code < 400
        return results

    async def handle_webhook(self, source: str, sender: str, message: str, notify: bool = False) -> Dict[str, Any]:
        """Process an inbound webhook message (Slack/n8n/custom) through ONYX."""
        reply = await self.handler(message)
        notified = await self.notify(f"[{source} | {sender}]\n{reply}") if notify else {}
        return {"source": source, "sender": sender, "response": reply, "notified": notified}

    def status(self) -> Dict[str, Any]:
        """Report channel configuration and active 24/7 listener telemetry."""
        return {
            "discord_bot": {
                "enabled": self.config.discord_enabled,
                "configured": bool(self.config.discord_bot_token),
                "running": self.discord_bot is not None,
                "connected": self.discord_bot.connected if self.discord_bot else False,
                "reconnect_count": self.discord_bot.reconnect_count if self.discord_bot else 0,
                "messages_processed": self.discord_bot.messages_processed if self.discord_bot else 0,
                "last_error": self.discord_bot.last_error if self.discord_bot else None,
            },
            "discord_webhook": {"configured": bool(self.config.discord_webhook_url)},
            "telegram_bot": {
                "enabled": self.config.telegram_enabled,
                "configured": bool(self.config.telegram_bot_token),
                "running": self.telegram_bot is not None,
                "connected": self.telegram_bot.connected if self.telegram_bot else False,
                "reconnect_count": self.telegram_bot.reconnect_count if self.telegram_bot else 0,
                "messages_processed": self.telegram_bot.messages_processed if self.telegram_bot else 0,
                "last_error": self.telegram_bot.last_error if self.telegram_bot else None,
            },
            "webhook": {
                "enabled": self.config.webhook_enabled,
                "outbound_configured": bool(self.config.outbound_webhook_url),
            },
        }
