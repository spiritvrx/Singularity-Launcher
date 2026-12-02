from __future__ import annotations

import base64
import json
import os
import zlib
from pathlib import Path
from typing import Any


def default_minecraft_dir() -> str:
    if os.name == "nt":
        appdata = os.getenv("APPDATA", str(Path.home() / "AppData" / "Roaming"))
        return str(Path(appdata) / ".singularity_mc")
    return str(Path.home() / ".singularity_mc")


DEFAULT_DATA: dict[str, Any] = {
    "minecraft_dir": default_minecraft_dir(),
    "account": {
        "signed_in": False,
        "name": "OfflinePlayer",
        "uuid": "",
        "access_token": "",
        "refresh_token": "",
        "source": "Offline",
    },
    "active_profile": "Fabric Default",
    "profiles": [
        {
            "name": "Fabric Default",
            "version": "1.21.4",
            "modded": True,
            "loader": "Fabric",
            "ram_mb": 4096,
        },
        {
            "name": "Forge Classic",
            "version": "1.20.1",
            "modded": True,
            "loader": "Forge",
            "ram_mb": 6144,
        },
        {
            "name": "Vanilla",
            "version": "26.3",
            "modded": False,
            "loader": "Fabric",
            "ram_mb": 4096,
        },
    ],
}


class ProfileStore:
    def __init__(self, storage_path: Path | None = None) -> None:
        self.storage_path = storage_path or Path(__file__).resolve().parent / "singularity_state.json"

    def load(self) -> dict[str, Any]:
        if not self.storage_path.exists():
            self.save(DEFAULT_DATA)
            return json.loads(json.dumps(DEFAULT_DATA))
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or not raw.get("profiles"):
                raise ValueError("Invalid state")
            return raw
        except Exception:
            self.save(DEFAULT_DATA)
            return json.loads(json.dumps(DEFAULT_DATA))

    def save(self, data: dict[str, Any]) -> None:
        self.storage_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    @staticmethod
    def export_share_code(profile: dict[str, Any]) -> str:
        payload = {
            "v": 1,
            "name": profile.get("name", "Shared Profile"),
            "version": profile.get("version", "1.21.4"),
            "modded": bool(profile.get("modded", True)),
            "loader": profile.get("loader", "Fabric"),
            "ram_mb": int(profile.get("ram_mb", 4096)),
        }
        compressed = zlib.compress(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        return "SING-" + base64.urlsafe_b64encode(compressed).decode("ascii")

    @staticmethod
    def decode_share_code(code: str) -> dict[str, Any]:
        cleaned = code.strip()
        if cleaned.startswith("SING-"):
            cleaned = cleaned[5:]
        raw = zlib.decompress(base64.urlsafe_b64decode(cleaned.encode("ascii")))
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or "version" not in data:
            raise ValueError("Invalid share code.")
        return {
            "name": data.get("name", "Imported Profile"),
            "version": data.get("version", "1.21.4"),
            "modded": bool(data.get("modded", True)),
            "loader": data.get("loader", "Fabric"),
            "ram_mb": int(data.get("ram_mb", 4096)),
        }