"""Background Telegram log. Sends at a steady pace and folds bursts into one message."""

import json
import os
import queue
import threading
import time
import urllib.request
from typing import Optional


class TelegramLog:
    def __init__(self) -> None:
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
        flag = os.getenv("TELEGRAM_ENABLED", "").strip().lower()
        self.enabled = bool(token and chat_id and flag not in ("0", "false", "no"))
        self.token = token
        self.chat_id = chat_id
        self.base = os.getenv("TELEGRAM_BASE_URL", "https://api.telegram.org").rstrip("/")
        self._queue: queue.Queue = queue.Queue()
        if self.enabled:
            threading.Thread(target=self._loop, name="telegram-log", daemon=True).start()

    def push(self, line: str) -> None:
        if self.enabled and line:
            self._queue.put(line)

    def _loop(self) -> None:
        while True:
            try:
                first = self._queue.get(timeout=3)
            except queue.Empty:
                continue
            lines = [first]
            while True:
                try:
                    lines.append(self._queue.get_nowait())
                except queue.Empty:
                    break
            if len(lines) == 1:
                text = lines[0]
            else:
                tail = "\n".join(lines[-8:])
                text = f"{len(lines)} درخواست تیک\n{tail}"
            self._send(text)
            time.sleep(3)

    def _send(self, text: str) -> None:
        payload = json.dumps({"chat_id": self.chat_id, "text": text}).encode()
        req = urllib.request.Request(
            f"{self.base}/bot{self.token}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp.read()
        except Exception:
            return
