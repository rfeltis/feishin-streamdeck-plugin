import hashlib
import io
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests
from PIL import Image

CATEGORIES: List[Tuple[str, str]] = [
    ("recent", "Recently Played"),
    ("frequent", "Most Played"),
    ("newest", "Recently Added"),
]

CATEGORY_LABELS: Dict[str, str] = dict(CATEGORIES)
PAGE_SIZE = 8


@dataclass
class AlbumItem:
    id: str
    name: str
    artist: str
    cover_art_id: Optional[str] = None
    year: Optional[int] = None


class NavidromeAlbumBrowser:
    """Fetches Recently Played / Most Played / Recently Added albums & covers from Navidrome (Subsonic API)."""

    def __init__(self, url: str = "", username: str = "", password: str = ""):
        self._lock = threading.RLock()
        self._url = url.strip().rstrip("/")
        self._username = username.strip()
        self._password = password

        self._category_index = 0  # 0=recent, 1=frequent, 2=newest
        self._page = 0
        self._albums: List[AlbumItem] = []
        self._loading = False
        self._error: Optional[str] = None
        self._fetch_seq = 0

        self._cover_cache: Dict[str, Image.Image] = {}
        self._cover_inflight: set[str] = set()
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="NavidromeCover")
        self._listeners: List[Callable[[], None]] = []

    def is_configured(self) -> bool:
        with self._lock:
            return bool(self._url and self._username and self._password)

    def configure(self, url: str, username: str, password: str) -> None:
        clean_url = (url or "").strip().rstrip("/")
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
                self._cover_cache.clear()
                self._albums = []
                self._error = None
        if changed and self.is_configured():
            self.refresh()
        elif changed:
            self._notify()

    def add_listener(self, cb: Callable[[], None]) -> None:
        with self._lock:
            if cb not in self._listeners:
                self._listeners.append(cb)

    def remove_listener(self, cb: Callable[[], None]) -> None:
        with self._lock:
            if cb in self._listeners:
                self._listeners.remove(cb)

    def get_category(self) -> Tuple[str, str]:
        with self._lock:
            return CATEGORIES[self._category_index]

    def get_page(self) -> int:
        with self._lock:
            return self._page

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            cat_key, cat_label = CATEGORIES[self._category_index]
            return {
                "configured": self.is_configured(),
                "category": cat_key,
                "category_label": cat_label,
                "page": self._page,
                "loading": self._loading,
                "error": self._error,
                "count": len(self._albums),
            }

    def get_slot(self, slot_index: int) -> Tuple[Optional[AlbumItem], Optional[Image.Image]]:
        with self._lock:
            if 0 <= slot_index < len(self._albums):
                album = self._albums[slot_index]
                cover = self._cover_cache.get(album.cover_art_id) if album.cover_art_id else None
                return album, (cover.copy() if cover is not None else None)
            return None, None

    def step_category(self, delta: int) -> None:
        with self._lock:
            self._category_index = (self._category_index + delta) % len(CATEGORIES)
            self._page = 0
        self.refresh()

    def step_page(self, delta: int) -> None:
        with self._lock:
            next_page = max(0, self._page + delta)
            # Don't advance past an empty/partial page
            if delta > 0 and len(self._albums) < PAGE_SIZE:
                return
            if next_page == self._page:
                return
            self._page = next_page
        self.refresh()

    def reset_page(self) -> None:
        with self._lock:
            self._page = 0
        self.refresh()

    def refresh(self) -> None:
        if not self.is_configured():
            with self._lock:
                self._albums = []
                self._loading = False
                self._error = "Configure Navidrome in plugin settings"
            self._notify()
            return

        with self._lock:
            self._fetch_seq += 1
            seq = self._fetch_seq
            cat_key, _ = CATEGORIES[self._category_index]
            page = self._page
            self._loading = True
            self._error = None

        self._notify()
        self._pool.submit(self._fetch_albums_worker, seq, cat_key, page)

    def _subsonic_params(self, extra: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            user = self._username
            password = self._password
        salt = secrets.token_hex(6)
        token = hashlib.md5(f"{password}{salt}".encode("utf-8")).hexdigest()
        params: Dict[str, Any] = {
            "u": user,
            "t": token,
            "s": salt,
            "v": "1.16.1",
            "c": "FeishinStreamDeck",
            "f": "json",
        }
        params.update(extra)
        return params

    def _fetch_albums_worker(self, seq: int, cat_key: str, page: int) -> None:
        with self._lock:
            base_url = self._url
        try:
            params = self._subsonic_params(
                {
                    "type": cat_key,
                    "size": PAGE_SIZE,
                    "offset": page * PAGE_SIZE,
                }
            )
            resp = requests.get(f"{base_url}/rest/getAlbumList2", params=params, timeout=6.0)
            resp.raise_for_status()
            payload = resp.json().get("subsonic-response", {})
            if payload.get("status") != "ok":
                err = (payload.get("error") or {}).get("message") or "Subsonic API error"
                raise RuntimeError(err)

            raw_albums = (payload.get("albumList2") or {}).get("album") or []
            items: List[AlbumItem] = []
            for a in raw_albums[:PAGE_SIZE]:
                if not isinstance(a, dict) or not a.get("id"):
                    continue
                items.append(
                    AlbumItem(
                        id=str(a["id"]),
                        name=str(a.get("name") or a.get("title") or "Unknown Album"),
                        artist=str(a.get("artist") or "Unknown Artist"),
                        cover_art_id=str(a["coverArt"]) if a.get("coverArt") else None,
                        year=int(a["year"]) if isinstance(a.get("year"), int) else None,
                    )
                )

            covers_to_fetch: List[str] = []
            with self._lock:
                if seq != self._fetch_seq:
                    return
                self._albums = items
                self._loading = False
                self._error = None
                for item in items:
                    cid = item.cover_art_id
                    if cid and cid not in self._cover_cache and cid not in self._cover_inflight:
                        self._cover_inflight.add(cid)
                        covers_to_fetch.append(cid)

            self._notify()

            for cid in covers_to_fetch:
                self._pool.submit(self._fetch_cover_worker, cid)

        except Exception as exc:
            with self._lock:
                if seq != self._fetch_seq:
                    return
                self._loading = False
                self._error = str(exc)
            self._notify()

    def _fetch_cover_worker(self, cover_art_id: str) -> None:
        with self._lock:
            base_url = self._url
        try:
            params = self._subsonic_params({"id": cover_art_id, "size": 160})
            resp = requests.get(f"{base_url}/rest/getCoverArt", params=params, timeout=6.0)
            if resp.ok and resp.content:
                img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
                with self._lock:
                    # Keep cache bounded
                    if len(self._cover_cache) > 120:
                        for old_key in list(self._cover_cache.keys())[:40]:
                            self._cover_cache.pop(old_key, None)
                    self._cover_cache[cover_art_id] = img
                self._notify()
        except Exception:
            pass
        finally:
            with self._lock:
                self._cover_inflight.discard(cover_art_id)

    def _notify(self) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for cb in listeners:
            try:
                cb()
            except Exception:
                pass
