import os
import sys
import time
from pathlib import Path
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

plugin_dir = str(Path(__file__).parent.absolute())
if plugin_dir not in sys.path:
    sys.path.insert(0, plugin_dir)

from src.backend.DeckManagement.InputIdentifier import Input
from src.backend.PluginManager.ActionBase import ActionBase
from src.backend.PluginManager.ActionHolder import ActionHolder
from src.backend.PluginManager.ActionInputSupport import ActionInputSupport
from src.backend.PluginManager.EventAssigner import EventAssigner
from src.backend.PluginManager.PluginBase import PluginBase

from feishin_client import FeishinDirectClient
from navidrome_browser import NavidromeAlbumBrowser
import icon_renderer

KEY_FEISHIN_URL = "feishin_url"
KEY_USERNAME = "username"
KEY_PASSWORD = "password"
KEY_NAVIDROME_URL = "navidrome_url"
KEY_NAVIDROME_USER = "navidrome_username"
KEY_NAVIDROME_PASS = "navidrome_password"
DEFAULT_FEISHIN_URL = "ws://127.0.0.1:4333"


class FeishinActionBase(ActionBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._registered_listener = False

    def on_ready(self):
        if not self._registered_listener:
            self.plugin_base.client.add_listener(self._on_state_update)
            self._registered_listener = True
        self.render_key()

    def on_tick(self):
        self.render_key()

    def on_remove(self):
        if self._registered_listener:
            self.plugin_base.client.remove_listener(self._on_state_update)
            self._registered_listener = False

    def _on_state_update(self, _state):
        self.render_key()

    def render_key(self):
        pass


class NowPlayingAction(FeishinActionBase):
    def on_key_down(self):
        if not self.plugin_base.client.is_connected():
            self.plugin_base.client.send_command("launchFeishin")
            return
        self.plugin_base.client.send_command("togglePlay")

    def render_key(self):
        client = self.plugin_base.client
        state = client.get_state()
        song = state.get("song") or {}
        duration = float(song.get("duration") or 0.0)
        pos = client.get_live_position()
        progress = (pos / duration) if duration > 0 else 0.0
        connected = client.is_connected()
        launching = bool(state.get("feishinLaunching"))

        title = song.get("name") or ("" if connected else ("Starting..." if launching else "Feishin Off"))
        artist = song.get("artistName") or ("" if connected else ("Please wait" if launching else "Tap to start"))

        img = icon_renderer.render_now_playing(
            title=title,
            artist=artist,
            is_playing=state.get("status") == "playing",
            progress=progress,
            artwork=client.get_artwork(),
            connected=connected,
        )
        self.set_media(image=img, size=1.0)


class PlayPauseAction(FeishinActionBase):
    def on_key_down(self):
        if not self.plugin_base.client.is_connected():
            self.plugin_base.client.send_command("launchFeishin")
            return
        self.plugin_base.client.send_command("togglePlay")

    def render_key(self):
        client = self.plugin_base.client
        state = client.get_state()
        img = icon_renderer.render_play_pause(
            is_playing=state.get("status") == "playing",
            artwork=client.get_artwork(),
        )
        self.set_media(image=img, size=1.0)


class LaunchFeishinAction(FeishinActionBase):
    def on_key_down(self):
        self.plugin_base.client.send_command("launchFeishin")

    def render_key(self):
        client = self.plugin_base.client
        state = client.get_state()
        img = icon_renderer.render_launch(
            connected=client.is_connected(),
            launching=bool(state.get("feishinLaunching")),
        )
        self.set_media(image=img, size=1.0)


class NextTrackAction(FeishinActionBase):
    def on_key_down(self):
        self.plugin_base.client.send_command("next")

    def render_key(self):
        self.set_media(image=icon_renderer.render_skip("next"), size=1.0)


class PreviousTrackAction(FeishinActionBase):
    def on_key_down(self):
        self.plugin_base.client.send_command("previous")

    def render_key(self):
        self.set_media(image=icon_renderer.render_skip("previous"), size=1.0)


class FavoriteAction(FeishinActionBase):
    def on_key_down(self):
        self.plugin_base.client.send_command("favorite")

    def render_key(self):
        state = self.plugin_base.client.get_state()
        song = state.get("song") or {}
        img = icon_renderer.render_favorite(bool(song.get("userFavorite")))
        self.set_media(image=img, size=1.0)


class ShuffleAction(FeishinActionBase):
    def on_key_down(self):
        self.plugin_base.client.send_command("shuffle")

    def render_key(self):
        state = self.plugin_base.client.get_state()
        img = icon_renderer.render_shuffle(bool(state.get("shuffle")))
        self.set_media(image=img, size=1.0)


class RepeatAction(FeishinActionBase):
    def on_key_down(self):
        self.plugin_base.client.send_command("repeat")

    def render_key(self):
        state = self.plugin_base.client.get_state()
        img = icon_renderer.render_repeat(str(state.get("repeat") or "none"))
        self.set_media(image=img, size=1.0)


class RatingAction(FeishinActionBase):
    def on_key_down(self):
        state = self.plugin_base.client.get_state()
        song = state.get("song") or {}
        current = int(song.get("userRating") or 0)
        next_rating = (current + 1) % 6
        self.plugin_base.client.send_command("rating", rating=next_rating)

    def render_key(self):
        state = self.plugin_base.client.get_state()
        song = state.get("song") or {}
        img = icon_renderer.render_rating(int(song.get("userRating") or 0))
        self.set_media(image=img, size=1.0)


class VolumeAction(FeishinActionBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._register_dial_events()

    def _register_dial_events(self):
        try:
            self.add_event_assigner(
                EventAssigner(
                    id="Volume Up",
                    ui_label="Volume Up",
                    default_events=[Input.Dial.Events.TURN_CW],
                    callback=self._on_turn_cw,
                )
            )
            self.add_event_assigner(
                EventAssigner(
                    id="Volume Down",
                    ui_label="Volume Down",
                    default_events=[Input.Dial.Events.TURN_CCW],
                    callback=self._on_turn_ccw,
                )
            )
        except Exception:
            pass

    def _get_mode(self) -> str:
        settings = self.get_settings() or {}
        return str(settings.get("mode", "mute"))

    def _get_step(self) -> int:
        settings = self.get_settings() or {}
        try:
            return max(1, min(25, int(settings.get("step", 5))))
        except Exception:
            return 5

    def _on_turn_cw(self, _data=None):
        self.plugin_base.client.send_command("volumeDelta", delta=self._get_step())

    def _on_turn_ccw(self, _data=None):
        self.plugin_base.client.send_command("volumeDelta", delta=-self._get_step())

    def on_key_down(self):
        mode = self._get_mode()
        if mode == "up":
            self.plugin_base.client.send_command("volumeDelta", delta=self._get_step())
        elif mode == "down":
            self.plugin_base.client.send_command("volumeDelta", delta=-self._get_step())
        else:
            self.plugin_base.client.send_command("toggleMute")

    def render_key(self):
        state = self.plugin_base.client.get_state()
        vol = int(state.get("volume") or 0)
        muted = bool(state.get("muted")) or vol == 0
        img = icon_renderer.render_volume(vol, muted, mode=self._get_mode())
        self.set_media(image=img, size=1.0)

    def get_config_rows(self):
        settings = self.get_settings() or {}
        modes = ["mute", "up", "down"]
        labels = ["Mute / Unmute (or Dial)", "Volume Up", "Volume Down"]

        mode_row = Adw.ComboRow(title="Key Action")
        model = Gtk.StringList.new(labels)
        mode_row.set_model(model)
        current_mode = settings.get("mode", "mute")
        mode_row.set_selected(modes.index(current_mode) if current_mode in modes else 0)

        def on_mode_change(row, _param):
            idx = row.get_selected()
            s = self.get_settings() or {}
            s["mode"] = modes[idx] if 0 <= idx < len(modes) else "mute"
            self.set_settings(s)
            self.render_key()

        mode_row.connect("notify::selected", on_mode_change)

        step_row = Adw.SpinRow.new_with_range(1, 25, 1)
        step_row.set_title("Volume Step (%)")
        step_row.set_value(self._get_step())

        def on_step_change(row, _param):
            s = self.get_settings() or {}
            s["step"] = int(row.get_value())
            self.set_settings(s)

        step_row.connect("notify::value", on_step_change)
        return [mode_row, step_row]


class AlbumBrowserActionBase(ActionBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._browser_registered = False

    def on_ready(self):
        if not self._browser_registered:
            self.plugin_base.browser.add_listener(self._on_browser_update)
            self._browser_registered = True
        self.render_key()

    def on_tick(self):
        self.render_key()

    def on_remove(self):
        if self._browser_registered:
            self.plugin_base.browser.remove_listener(self._on_browser_update)
            self._browser_registered = False

    def _on_browser_update(self):
        self.render_key()

    def render_key(self):
        pass


class AlbumSlotAction(AlbumBrowserActionBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._queued_until = 0.0
        self._client_registered = False

    def on_ready(self):
        if not self._client_registered:
            self.plugin_base.client.add_listener(self._on_client_update)
            self._client_registered = True
        super().on_ready()

    def on_remove(self):
        if self._client_registered:
            self.plugin_base.client.remove_listener(self._on_client_update)
            self._client_registered = False
        super().on_remove()

    def _on_client_update(self, _state):
        self.render_key()

    def _get_slot(self) -> int:
        settings = self.get_settings() or {}
        try:
            return max(0, min(7, int(settings.get("slot", 0))))
        except Exception:
            return 0

    def _get_play_type(self) -> str:
        settings = self.get_settings() or {}
        val = str(settings.get("play_type", "now"))
        return val if val in ("now", "last", "next") else "now"

    def on_key_down(self):
        slot = self._get_slot()
        album, _ = self.plugin_base.browser.get_slot(slot)
        if not album:
            self.plugin_base.browser.refresh()
            return

        result = self.plugin_base.client.play_album_or_launch(
            album_id=album.id,
            play_type=self._get_play_type(),
        )
        if result == "sent":
            self._queued_until = time.time() + 1.5
        self.render_key()

    def render_key(self):
        slot = self._get_slot()
        browser = self.plugin_base.browser
        client = self.plugin_base.client
        status = browser.get_status()
        album, cover = browser.get_slot(slot)

        if not status["configured"]:
            img = icon_renderer.render_album_slot("", "", None, slot + 1, empty_msg="Set Navidrome")
        elif status["loading"] and album is None:
            img = icon_renderer.render_album_slot("", "", None, slot + 1, empty_msg="Loading...")
        elif album is None:
            msg = status["error"] or "No Album"
            img = icon_renderer.render_album_slot("", "", None, slot + 1, empty_msg=msg)
        else:
            is_starting = client.get_pending_album_id() == album.id
            is_played = time.time() < self._queued_until or client.was_recently_played_album(album.id, window=2.0)
            if is_starting:
                flash = True
                flash_label = "Starting..."
                flash_color = (217, 119, 6, 235)
            elif is_played:
                flash = True
                flash_label = "Playing!" if self._get_play_type() == "now" else "Queued!"
                flash_color = (22, 163, 74, 235)
            else:
                flash = False
                flash_label = "Playing!"
                flash_color = (22, 163, 74, 235)
            img = icon_renderer.render_album_slot(
                title=album.name,
                artist=album.artist,
                cover=cover,
                slot_num=slot + 1,
                queued_flash=flash,
                flash_text=flash_label,
                flash_color=flash_color,
            )
        self.set_media(image=img, size=1.0)

    def get_config_rows(self):
        slot_row = Adw.SpinRow.new_with_range(1, 8, 1)
        slot_row.set_title("Album Slot (1-8)")
        slot_row.set_value(self._get_slot() + 1)

        def on_slot_change(row, _param):
            s = self.get_settings() or {}
            s["slot"] = int(row.get_value()) - 1
            self.set_settings(s)
            self.render_key()

        slot_row.connect("notify::value", on_slot_change)

        play_types = ["last", "next", "now"]
        labels = ["Enqueue (Add to End)", "Play Next", "Play Now"]
        play_row = Adw.ComboRow(title="On Press")
        play_row.set_model(Gtk.StringList.new(labels))
        cur = self._get_play_type()
        play_row.set_selected(play_types.index(cur) if cur in play_types else 0)

        def on_play_change(row, _param):
            idx = row.get_selected()
            s = self.get_settings() or {}
            s["play_type"] = play_types[idx] if 0 <= idx < len(play_types) else "last"
            self.set_settings(s)

        play_row.connect("notify::selected", on_play_change)
        return [slot_row, play_row]


class AlbumCategoryDialAction(AlbumBrowserActionBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        try:
            self.add_event_assigner(
                EventAssigner(
                    id="Next Category",
                    ui_label="Next Category",
                    default_events=[Input.Dial.Events.TURN_CW],
                    callback=self._on_cw,
                )
            )
            self.add_event_assigner(
                EventAssigner(
                    id="Previous Category",
                    ui_label="Previous Category",
                    default_events=[Input.Dial.Events.TURN_CCW],
                    callback=self._on_ccw,
                )
            )
        except Exception:
            pass

    def _on_cw(self, _data=None):
        self.plugin_base.browser.step_category(1)

    def _on_ccw(self, _data=None):
        self.plugin_base.browser.step_category(-1)

    def on_key_down(self):
        self.plugin_base.browser.refresh()

    def render_key(self):
        st = self.plugin_base.browser.get_status()
        sub = "Loading..." if st["loading"] else f"Page {st['page'] + 1} · Press Refresh"
        img = icon_renderer.render_browser_dial(st["category_label"], sub, highlight=True)
        self.set_media(image=img, size=1.0)


class AlbumPageDialAction(AlbumBrowserActionBase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        try:
            self.add_event_assigner(
                EventAssigner(
                    id="Next Page",
                    ui_label="Next Page",
                    default_events=[Input.Dial.Events.TURN_CW],
                    callback=self._on_cw,
                )
            )
            self.add_event_assigner(
                EventAssigner(
                    id="Previous Page",
                    ui_label="Previous Page",
                    default_events=[Input.Dial.Events.TURN_CCW],
                    callback=self._on_ccw,
                )
            )
        except Exception:
            pass

    def _on_cw(self, _data=None):
        self.plugin_base.browser.step_page(1)

    def _on_ccw(self, _data=None):
        self.plugin_base.browser.step_page(-1)

    def on_key_down(self):
        self.plugin_base.browser.reset_page()

    def render_key(self):
        st = self.plugin_base.browser.get_status()
        img = icon_renderer.render_browser_dial(
            f"Page {st['page'] + 1}",
            st["category_label"],
            highlight=False,
        )
        self.set_media(image=img, size=1.0)


class FeishinCompanionPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.has_plugin_settings = True

        # Ensure plugin thumbnail exists
        assets_dir = os.path.join(self.PATH, "assets")
        os.makedirs(assets_dir, exist_ok=True)
        icon_file = os.path.join(assets_dir, "plugin_icon.png")
        if not os.path.exists(icon_file):
            icon_renderer.render_plugin_icon().save(icon_file)

        settings = self.get_settings() or {}
        feishin_url = str(settings.get(KEY_FEISHIN_URL) or DEFAULT_FEISHIN_URL)
        username = str(settings.get(KEY_USERNAME) or "")
        password = str(settings.get(KEY_PASSWORD) or "")

        self.client = FeishinDirectClient(
            url=feishin_url,
            username=username,
            password=password,
        )
        self.client.start()

        nav_url = str(settings.get(KEY_NAVIDROME_URL) or "")
        nav_user = str(settings.get(KEY_NAVIDROME_USER) or "")
        nav_pass = str(settings.get(KEY_NAVIDROME_PASS) or "")
        self.browser = NavidromeAlbumBrowser(
            url=nav_url,
            username=nav_user,
            password=nav_pass,
        )
        if self.browser.is_configured():
            self.browser.refresh()

        self._url_entry: Optional[Adw.EntryRow] = None
        self._user_entry: Optional[Adw.EntryRow] = None
        self._pass_entry: Optional[Adw.PasswordEntryRow] = None
        self._nav_url_entry: Optional[Adw.EntryRow] = None
        self._nav_user_entry: Optional[Adw.EntryRow] = None
        self._nav_pass_entry: Optional[Adw.PasswordEntryRow] = None

        actions = [
            ("AlbumSlot", "Album Slot (1-8)", AlbumSlotAction),
            ("AlbumCategoryDial", "Album Category Dial", AlbumCategoryDialAction),
            ("AlbumPageDial", "Album Page Dial", AlbumPageDialAction),
            ("NowPlaying", "Now Playing", NowPlayingAction),
            ("PlayPause", "Play / Pause", PlayPauseAction),
            ("LaunchFeishin", "Launch Feishin", LaunchFeishinAction),
            ("NextTrack", "Next Track", NextTrackAction),
            ("PreviousTrack", "Previous Track", PreviousTrackAction),
            ("Favorite", "Favorite (Heart)", FavoriteAction),
            ("Shuffle", "Shuffle", ShuffleAction),
            ("Repeat", "Repeat", RepeatAction),
            ("Rating", "Rate Track (0-5)", RatingAction),
            ("Volume", "Volume / Mute", VolumeAction),
        ]

        for suffix, name, cls in actions:
            self.add_action_holder(
                ActionHolder(
                    plugin_base=self,
                    action_base=cls,
                    action_id_suffix=suffix,
                    action_name=name,
                    action_support={
                        Input.Key: ActionInputSupport.SUPPORTED,
                        Input.Dial: ActionInputSupport.SUPPORTED,
                        Input.Touchscreen: ActionInputSupport.UNTESTED,
                    },
                )
            )

        self.register(
            plugin_name="Feishin Companion",
            github_repo="https://github.com/rfeltis/feishin-streamdeck-plugin",
            plugin_version="1.1.0",
            app_version="1.5.0-beta",
        )

        page_path = os.path.join(self.PATH, "pages", "FeishinAlbumsSDPlus.json")
        if os.path.exists(page_path):
            self.register_page(page_path)

    def get_settings_area(self):
        settings = self.get_settings() or {}
        group = Adw.PreferencesGroup(title="Feishin & Navidrome")

        self._url_entry = Adw.EntryRow(title="Feishin WebSocket URL")
        self._url_entry.set_text(str(settings.get(KEY_FEISHIN_URL) or DEFAULT_FEISHIN_URL))
        self._url_entry.connect("notify::text", self._on_settings_changed)
        group.add(self._url_entry)

        self._user_entry = Adw.EntryRow(title="Feishin Remote Username")
        self._user_entry.set_text(str(settings.get(KEY_USERNAME) or ""))
        self._user_entry.connect("notify::text", self._on_settings_changed)
        group.add(self._user_entry)

        self._pass_entry = Adw.PasswordEntryRow(title="Feishin Remote Password")
        self._pass_entry.set_text(str(settings.get(KEY_PASSWORD) or ""))
        self._pass_entry.connect("notify::text", self._on_settings_changed)
        group.add(self._pass_entry)

        self._nav_url_entry = Adw.EntryRow(title="Navidrome URL (for Album Browser)")
        self._nav_url_entry.set_text(str(settings.get(KEY_NAVIDROME_URL) or ""))
        self._nav_url_entry.connect("notify::text", self._on_settings_changed)
        group.add(self._nav_url_entry)

        self._nav_user_entry = Adw.EntryRow(title="Navidrome Username")
        self._nav_user_entry.set_text(str(settings.get(KEY_NAVIDROME_USER) or ""))
        self._nav_user_entry.connect("notify::text", self._on_settings_changed)
        group.add(self._nav_user_entry)

        self._nav_pass_entry = Adw.PasswordEntryRow(title="Navidrome Password")
        self._nav_pass_entry.set_text(str(settings.get(KEY_NAVIDROME_PASS) or ""))
        self._nav_pass_entry.connect("notify::text", self._on_settings_changed)
        group.add(self._nav_pass_entry)

        return group

    def _on_settings_changed(self, _widget, _param):
        if not self._url_entry or not self._user_entry or not self._pass_entry:
            return
        url = self._url_entry.get_text().strip() or DEFAULT_FEISHIN_URL
        username = self._user_entry.get_text().strip()
        password = self._pass_entry.get_text()
        nav_url = self._nav_url_entry.get_text().strip() if self._nav_url_entry else ""
        nav_user = self._nav_user_entry.get_text().strip() if self._nav_user_entry else ""
        nav_pass = self._nav_pass_entry.get_text() if self._nav_pass_entry else ""

        settings = self.get_settings() or {}
        settings[KEY_FEISHIN_URL] = url
        settings[KEY_USERNAME] = username
        settings[KEY_PASSWORD] = password
        settings[KEY_NAVIDROME_URL] = nav_url
        settings[KEY_NAVIDROME_USER] = nav_user
        settings[KEY_NAVIDROME_PASS] = nav_pass
        self.set_settings(settings)

        self.client.configure(url, username, password)
        self.browser.configure(nav_url, nav_user, nav_pass)
