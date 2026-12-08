import base64
import io
import json
import os
import subprocess
import threading
import time
import uuid
from typing import Any, Callable, Dict, Optional

import websocket
from PIL import Image


class FeishinDirectClient:
    """Thread-safe direct WebSocket client for Feishin's Remote Control Server."""

    def __init__(
        self,
        url: str = "ws://127.0.0.1:4333",
        username: str = "",
        password: str = "",
    ):
        self._lock = threading.RLock()
        self._url = self._normalize_ws_url(url)
        self._username = username.strip()
        self._password = password
        self._pre_mute_volume = 50
        self._current_image_url: Optional[str] = None
        self._state: Dict[str, Any] = {
            "feishinConnected": False,
            "feishinLaunching": False,
            "feishinAuthFailed": False,
            "feishinError": None,
            "status": "stopped",
            "song": None,
            "position": 0.0,
            "positionUpdatedAt": int(time.time() * 1000),
            "volume": 100,
            "muted": False,
            "shuffle": False,
            "repeat": "none",
        }
        self._ws_open = False
        self._authenticated = False
        self._artwork_image: Optional[Image.Image] = None
        self._ws: Optional[websocket.WebSocketApp] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._launch_until = 0.0
        self._pending_album: Optional[Dict[str, Any]] = None
        self._last_played_album_id: Optional[str] = None
        self._last_played_album_at: float = 0.0
        self._listeners: list[Callable[[Dict[str, Any]], None]] = []

    @staticmethod
    def _normalize_ws_url(url: str) -> str:
        raw = (url or "ws://127.0.0.1:4333").strip().rstrip("/")
        if raw.startswith("https://"):
            return "wss://" + raw[len("https://") :]
        if raw.startswith("http://"):
            return "ws://" + raw[len("http://") :]
        if not raw.startswith(("ws://", "wss://")):
            return "ws://" + raw
        return raw

    def configure(self, url: str, username: str = "", password: str = "") -> None:
        clean_url = self._normalize_ws_url(url)
        clean_user = (username or "").strip()
        clean_pass = password or ""
        with self._lock:
            changed = (
                clean_url != self._url
                or clean_user != self._username
                or clean_pass != self._password
            )
            self._url = clean_url
            self._username = clean_user
            self._password = clean_pass
        if changed:
            self.restart()

    def add_listener(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        with self._lock:
            if callback in self._listeners:
                self._listeners.remove(callback)

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._wake_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop, name="FeishinDirectWS", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        with self._lock:
            ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass

    def restart(self) -> None:
        self.stop()
        with self._lock:
            t = self._thread
        if t and t.is_alive():
            t.join(timeout=2.0)
        self.start()

    def is_connected(self) -> bool:
        with self._lock:
            return self._ws_open and self._authenticated

    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            state = dict(self._state)
            if state["feishinLaunching"] and time.time() > self._launch_until:
                self._state["feishinLaunching"] = False
                state["feishinLaunching"] = False
            return state

    def get_live_position(self) -> float:
        with self._lock:
            pos = float(self._state.get("position") or 0.0)
            if self._state.get("status") != "playing":
                return pos
            updated_at = float(self._state.get("positionUpdatedAt") or (time.time() * 1000))
            elapsed = max(0.0, (time.time() * 1000 - updated_at) / 1000.0)
            song = self._state.get("song") or {}
            duration = float(song.get("duration") or 0.0)
            return min(duration, pos + elapsed) if duration > 0 else pos + elapsed

    def get_artwork(self) -> Optional[Image.Image]:
        with self._lock:
            return self._artwork_image.copy() if self._artwork_image is not None else None

    def launch_feishin(self) -> bool:
        with self._lock:
            if self.is_connected():
                return True
            if self._state.get("feishinLaunching") and time.time() < self._launch_until:
                self._wake_event.set()
                return True

        home_dir = os.path.expanduser("~")

        # Check if Feishin is already running on the host
        try:
            check = subprocess.run(
                [
                    "flatpak-spawn",
                    "--host",
                    f"--directory={home_dir}",
                    "pgrep",
                    "-f",
                    "[/]usr/lib/feishin/app.asar",
                ],
                cwd=home_dir,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            already_running = check.returncode == 0
        except Exception:
            already_running = False

        if not already_running:
            launched = False
            # Preferred: transient systemd user service via flatpak-spawn (detaches cleanly, no zombie)
            try:
                res = subprocess.run(
                    [
                        "flatpak-spawn",
                        "--host",
                        f"--directory={home_dir}",
                        "systemd-run",
                        "--user",
                        "--collect",
                        "/usr/bin/feishin",
                    ],
                    cwd=home_dir,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                launched = res.returncode == 0
            except Exception:
                launched = False

            if not launched:
                for cmd in (
                    ["flatpak-spawn", "--host", f"--directory={home_dir}", "/usr/bin/feishin"],
                    ["/usr/bin/feishin"],
                ):
                    try:
                        subprocess.Popen(
                            cmd,
                            cwd=home_dir,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        launched = True
                        break
                    except Exception:
                        continue
            if not launched:
                return False

        with self._lock:
            self._state["feishinLaunching"] = True
            self._launch_until = time.time() + 25.0
        self._wake_event.set()
        self._notify()
        return True

    def get_pending_album_id(self) -> Optional[str]:
        with self._lock:
            pending = self._pending_album
            if not pending:
                return None
            if time.time() > float(pending.get("expiresAt", 0.0)):
                self._pending_album = None
                return None
            return str(pending.get("id") or "") or None

    def was_recently_played_album(self, album_id: str, window: float = 2.0) -> bool:
        with self._lock:
            return (
                bool(album_id)
                and self._last_played_album_id == album_id
                and (time.time() - self._last_played_album_at) < window
            )

    def play_album_or_launch(self, album_id: str, play_type: str = "now") -> str:
        album_id = str(album_id or "")
        if not album_id:
            return "failed"
        if self.is_connected():
            ok = self.send_command("playAlbum", id=album_id, playType=play_type)
            if ok:
                with self._lock:
                    self._last_played_album_id = album_id
                    self._last_played_album_at = time.time()
                self._notify()
                return "sent"
            return "failed"

        if not self.launch_feishin():
            return "failed"

        with self._lock:
            self._pending_album = {
                "id": album_id,
                "playType": play_type,
                "expiresAt": time.time() + 30.0,
            }
        self._notify()
        return "launching"

    def _schedule_pending_album_flush(self) -> None:
        with self._lock:
            pending = self._pending_album
            if not pending:
                return
            if time.time() > float(pending.get("expiresAt", 0.0)):
                self._pending_album = None
                return
            album_id = str(pending.get("id") or "")
            play_type = str(pending.get("playType") or "now")
            self._pending_album = None

        if not album_id:
            return

        def _dispatch() -> None:
            if not self.is_connected():
                return
            ok = self.send_command("playAlbum", id=album_id, playType=play_type)
            if ok:
                with self._lock:
                    self._last_played_album_id = album_id
                    self._last_played_album_at = time.time()
                self._notify()

        timer = threading.Timer(0.5, _dispatch)
        timer.daemon = True
        timer.start()

    def send_command(self, action: str, **kwargs: Any) -> bool:
        if action == "launchFeishin":
            return self.launch_feishin()

        with self._lock:
            if not self._ws_open or self._ws is None:
                return False
            state = self._state

            if action == "play":
                return self._send_raw({"event": "play"})
            if action == "pause":
                return self._send_raw({"event": "pause"})
            if action == "togglePlay":
                ev = "pause" if state.get("status") == "playing" else "play"
                return self._send_raw({"event": ev})
            if action == "next":
                return self._send_raw({"event": "next"})
            if action == "previous":
                return self._send_raw({"event": "previous"})
            if action == "shuffle":
                return self._send_raw({"event": "shuffle"})
            if action == "repeat":
                return self._send_raw({"event": "repeat"})
            if action == "favorite":
                song = state.get("song")
                if not song or not song.get("id"):
                    return False
                next_fav = (
                    bool(kwargs["favorite"])
                    if "favorite" in kwargs
                    else not bool(song.get("userFavorite"))
                )
                return self._send_raw({"event": "favorite", "id": song["id"], "favorite": next_fav})
            if action == "rating":
                song = state.get("song")
                if not song or not song.get("id"):
                    return False
                rating = max(0, min(5, int(kwargs.get("rating", 0))))
                return self._send_raw({"event": "rating", "id": song["id"], "rating": rating})
            if action == "volume":
                vol = max(0, min(100, int(round(float(kwargs.get("volume", 0))))))
                self._update_volume(vol)
                return self._send_raw({"event": "volume", "volume": vol})
            if action == "volumeDelta":
                delta = int(kwargs.get("delta", 0))
                base = 0 if state.get("muted") else int(state.get("volume") or 0)
                vol = max(0, min(100, base + delta))
                self._update_volume(vol)
                return self._send_raw({"event": "volume", "volume": vol})
            if action == "playAlbum":
                album_id = str(kwargs.get("id") or "")
                if not album_id:
                    return False
                play_type = str(kwargs.get("playType") or "last")
                return self._send_raw(
                    {
                        "event": "play-album",
                        "id": album_id,
                        "playType": play_type,
                        "requestId": str(uuid.uuid4()),
                    }
                )
            if action == "toggleMute":
                if state.get("muted") or int(state.get("volume") or 0) == 0:
                    restore = self._pre_mute_volume if self._pre_mute_volume > 0 else 50
                    self._state["muted"] = False
                    self._send_raw({"event": "volume", "volume": restore})
                else:
                    cur = int(state.get("volume") or 0)
                    if cur > 0:
                        self._pre_mute_volume = cur
                    self._state["muted"] = True
                    self._send_raw({"event": "volume", "volume": 0})
                self._notify()
                return True
        return False

    def _send_raw(self, payload: Dict[str, Any]) -> bool:
        ws = self._ws
        if ws is None or not self._ws_open:
            return False
        try:
            ws.send(json.dumps(payload))
            return True
        except Exception:
            return False

    def _run_loop(self) -> None:
        backoff = 1.0
        while not self._stop_event.is_set():
            with self._lock:
                url = self._url
                username = self._username
                password = self._password

            def on_open(ws_inst: Any) -> None:
                nonlocal backoff
                backoff = 1.0
                with self._lock:
                    self._ws_open = True
                    self._state["feishinAuthFailed"] = False
                    self._state["feishinError"] = None
                    if username or password:
                        self._authenticated = False
                        b64 = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
                        ws_inst.send(json.dumps({"event": "authenticate", "header": f"Basic {b64}"}))
                    else:
                        self._authenticated = True
                        self._state["feishinConnected"] = True
                        self._state["feishinLaunching"] = False
                self._notify()

            def on_message(_ws_inst: Any, message: str) -> None:
                try:
                    msg = json.loads(message)
                except Exception:
                    return
                self._handle_feishin_event(str(msg.get("event") or ""), msg.get("data"))

            def on_close(_ws_inst: Any, code: Any, reason: Any) -> None:
                with self._lock:
                    self._ws_open = False
                    self._authenticated = False
                    self._state["feishinConnected"] = False
                    if code == 4004:
                        self._state["feishinAuthFailed"] = True
                        self._state["feishinError"] = str(reason or "Invalid credentials")
                self._notify()

            def on_error(_ws_inst: Any, _err: Any) -> None:
                with self._lock:
                    self._ws_open = False
                    self._authenticated = False
                    self._state["feishinConnected"] = False

            ws_app = websocket.WebSocketApp(
                url,
                on_open=on_open,
                on_message=on_message,
                on_close=on_close,
                on_error=on_error,
            )
            with self._lock:
                self._ws = ws_app

            try:
                ws_app.run_forever(ping_interval=15, ping_timeout=8)
            except Exception:
                pass

            if self._stop_event.is_set():
                break

            with self._lock:
                fast = self._state.get("feishinLaunching") and time.time() < self._launch_until
                auth_fail = self._state.get("feishinAuthFailed")
            wait_s = 1.0 if fast else (8.0 if auth_fail else backoff)
            self._wake_event.clear()
            if not self._stop_event.is_set():
                self._wake_event.wait(wait_s)
            if not fast:
                backoff = min(8.0, backoff * 1.5)

    def _handle_feishin_event(self, event: str, data: Any) -> None:
        request_proxy = False
        flush_pending = False
        with self._lock:
            # Receiving any server event confirms authentication succeeded
            if not self._authenticated:
                self._authenticated = True
                self._state["feishinConnected"] = True
                self._state["feishinLaunching"] = False
                self._state["feishinAuthFailed"] = False
                self._state["feishinError"] = None
                if self._pending_album is not None:
                    flush_pending = True

            if event == "state" and isinstance(data, dict):
                if self._pending_album is not None:
                    flush_pending = True
                if data.get("status") in ("playing", "paused", "stopped"):
                    self._state["status"] = data["status"]
                if isinstance(data.get("position"), (int, float)):
                    self._state["position"] = float(data["position"])
                    self._state["positionUpdatedAt"] = int(time.time() * 1000)
                if isinstance(data.get("volume"), (int, float)):
                    self._update_volume(int(round(float(data["volume"]))))
                if isinstance(data.get("shuffle"), bool):
                    self._state["shuffle"] = data["shuffle"]
                if data.get("repeat") in ("none", "all", "one"):
                    self._state["repeat"] = data["repeat"]
                if "song" in data:
                    request_proxy = self._apply_song(data.get("song"))
            elif event == "song":
                request_proxy = self._apply_song(data)
            elif event == "playback" and data in ("playing", "paused", "stopped"):
                self._state["status"] = data
                self._state["positionUpdatedAt"] = int(time.time() * 1000)
            elif event == "position" and isinstance(data, (int, float)):
                self._state["position"] = float(data)
                self._state["positionUpdatedAt"] = int(time.time() * 1000)
            elif event == "volume" and isinstance(data, (int, float)):
                self._update_volume(int(round(float(data))))
            elif event == "shuffle" and isinstance(data, bool):
                self._state["shuffle"] = data
            elif event == "repeat" and data in ("none", "all", "one"):
                self._state["repeat"] = data
            elif event == "favorite" and isinstance(data, dict):
                song = self._state.get("song")
                if song and data.get("id") == song.get("id") and isinstance(data.get("favorite"), bool):
                    song["userFavorite"] = data["favorite"]
            elif event == "rating" and isinstance(data, dict):
                song = self._state.get("song")
                if song and data.get("id") == song.get("id") and isinstance(data.get("rating"), (int, float)):
                    song["userRating"] = int(data["rating"])
            elif event == "proxy" and isinstance(data, str) and data:
                try:
                    raw_bytes = base64.b64decode(data)
                    self._artwork_image = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
                except Exception:
                    pass

        if request_proxy:
            self._send_raw({"event": "proxy"})
        if flush_pending:
            self._schedule_pending_album_flush()
        self._notify()

    def _update_volume(self, vol: int) -> None:
        clamped = max(0, min(100, vol))
        self._state["volume"] = clamped
        if clamped > 0:
            self._pre_mute_volume = clamped
            self._state["muted"] = False
        else:
            self._state["muted"] = True

    def _apply_song(self, raw: Any) -> bool:
        prev_id = (self._state.get("song") or {}).get("id")
        prev_img = self._current_image_url

        if not isinstance(raw, dict) or not raw.get("id"):
            self._state["song"] = None
            self._current_image_url = None
            self._artwork_image = None
            return False

        artists = raw.get("artists")
        artist_name = raw.get("artistName")
        if not artist_name and isinstance(artists, list):
            artist_name = ", ".join(str(a.get("name", "")) for a in artists if isinstance(a, dict) and a.get("name"))
        duration_ms = raw.get("duration") or 0
        duration_sec = (float(duration_ms) / 1000.0) if isinstance(duration_ms, (int, float)) and duration_ms > 0 else 0.0

        self._state["song"] = {
            "id": str(raw["id"]),
            "name": str(raw.get("name") or "Unknown Track"),
            "artistName": str(artist_name or "Unknown Artist"),
            "album": raw.get("album"),
            "duration": duration_sec,
            "userFavorite": bool(raw.get("userFavorite")),
            "userRating": int(raw.get("userRating") or 0),
        }

        next_img = raw.get("imageUrl")
        self._current_image_url = next_img if isinstance(next_img, str) else None
        changed = self._state["song"]["id"] != prev_id or self._current_image_url != prev_img
        if changed:
            if not self._current_image_url:
                self._artwork_image = None
                return False
            return True
        return False

    def _notify(self) -> None:
        with self._lock:
            listeners = list(self._listeners)
            snapshot = dict(self._state)
        for cb in listeners:
            try:
                cb(snapshot)
            except Exception:
                pass
