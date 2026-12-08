# Feishin Stream Deck Plugin (StreamController)

A native **StreamController** (Elgato Stream Deck / Stream Deck+ on Linux) plugin that connects directly to **Feishin**'s built-in Remote Control WebSocket server and your **Navidrome** (Subsonic/OpenSubsonic) server — no extra background daemon required.

## Features

- **8-Album Visual Browser (Stream Deck+ & Keys)**: Display 8 album cover thumbnails at a time from Navidrome (**Recently Played**, **Most Played**, or **Recently Added**), scroll categories and pages with Stream Deck+ dials, and press any album key to **Play Now** (or configure per key to **Play Next** / **Enqueue**).
- **Direct Feishin Playback Controls**: Live **Now Playing** (album art, track/artist, progress bar), **Play / Pause**, **Next / Previous Track**, **Volume / Mute** (supports keys and Stream Deck+ rotary dials), **Shuffle**, **Repeat**, **Favorite (Heart)**, and **Star Rating (0–5)**.
- **Launch Feishin**: Start `/usr/bin/feishin` directly from your Stream Deck (supports Flatpak StreamController via `flatpak-spawn --host`). Pressing **Now Playing**, **Play / Pause**, or an **Album Slot** while Feishin is closed will also launch it automatically.
- **Pre-built Stream Deck+ Page**: Automatically registers `FeishinAlbumsSDPlus` with all 8 album slots + Category, Page, Play/Pause, and Volume dials ready to use.

---

## Setup

### 1. Enable Remote Control in Feishin

1. Open **Feishin** on your desktop.
2. Go to **Settings → Window → Remote**.
3. Enable **Remote Control**.
4. Leave the port at the default **`4333`** (or note your custom port).
5. *(Recommended)* Set a **Username** and **Password** in Feishin's Remote settings (or leave them blank if you only allow unauthenticated local connections).

### 2. Install the Plugin in StreamController

Clone this repository and symlink (or copy) `streamcontroller-plugin/com_stryke_FeishinCompanion` into your StreamController plugins directory:

**Flatpak (default):**
```bash
git clone https://github.com/rfeltis/feishin-streamdeck-plugin.git
ln -s "$(pwd)/feishin-streamdeck-plugin/streamcontroller-plugin/com_stryke_FeishinCompanion" \
  ~/.var/app/com.core447.StreamController/data/plugins/com_stryke_FeishinCompanion
```

**Native install:**
```bash
ln -s "$(pwd)/feishin-streamdeck-plugin/streamcontroller-plugin/com_stryke_FeishinCompanion" \
  ~/.local/share/StreamController/plugins/com_stryke_FeishinCompanion
```

Restart **StreamController** so it discovers the plugin.

### 3. Configure Plugin Settings

In **StreamController**, go to **Plugins → Feishin Companion → Settings**:

- **Feishin WebSocket URL**: `ws://127.0.0.1:4333` (match your Feishin Remote port)
- **Feishin Remote Username / Password**: Must match what you set in Feishin's **Settings → Window → Remote**
- **Navidrome URL / Username / Password** *(required for the 8-album thumbnail browser)*: Your Navidrome / Subsonic server URL (e.g. `https://navidrome.example.com` or `http://127.0.0.1:4533`) and account credentials

---

## Available Actions

| Action | Input | Behavior |
| --- | --- | --- |
| **Album Slot (1–8)** | Key | Shows album cover thumbnail + title/artist. Press to **Play Now** (configurable to Play Next or Enqueue). |
| **Album Category Dial** | Dial / Key | Turn to switch between **Recently Played ↔ Most Played ↔ Recently Added**; press to refresh. |
| **Album Page Dial** | Dial / Key | Turn to page through albums in groups of 8; press to jump back to Page 1. |
| **Now Playing** | Key | Live album art, title, artist, and progress bar. Press to Play/Pause (or launch Feishin if closed). |
| **Play / Pause** | Key / Dial | Dynamic Play/Pause icon over dimmed album art. Press to toggle (or launch Feishin if closed). |
| **Launch Feishin** | Key | Starts `/usr/bin/feishin` when offline and shows live Running / Starting / Start status. |
| **Next Track / Previous Track** | Key | Skip forward or backward. |
| **Favorite (Heart)** | Key | Shows current favorite state; press to toggle. |
| **Shuffle / Repeat** | Key | Shows active state (Repeat cycles Off → All → One); press to toggle. |
| **Rate Track (0–5)** | Key | Displays current star rating; press to cycle 0–5 stars. |
| **Volume / Mute** | Dial / Key | Rotate dial to adjust volume (configurable step %); press to Mute/Unmute (remembers previous volume). Keys can also be set to Volume Up or Volume Down. |

## Requirements

- **Feishin** desktop player (v1.17+ with Remote Control enabled)
- **StreamController** (uses built-in `Pillow`, `requests`, and `websocket-client` — no extra Python packages needed)
- **Navidrome** (or any Subsonic/OpenSubsonic-compatible server) for the 8-album browser actions
