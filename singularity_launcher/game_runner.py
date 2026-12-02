from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path
from typing import Any

import minecraft_launcher_lib as mclib
from PySide6.QtCore import QThread, Signal

from auth_manager import refresh_account_if_needed


class GameLaunchWorker(QThread):
    status_update = Signal(str)
    progress_update = Signal(int, int)
    account_refreshed = Signal(dict)
    launched = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        profile: dict[str, Any],
        account: dict[str, Any],
        mc_dir: str,
    ) -> None:
        super().__init__()
        self.profile = profile
        self.account = account
        self.mc_dir = mc_dir

    def run(self) -> None:
        try:
            mc_version = self.profile.get("version", "1.21.4")
            modded = bool(self.profile.get("modded", True))
            loader = self.profile.get("loader", "Fabric") if modded else "Vanilla"
            ram_mb = int(self.profile.get("ram_mb", 4096))
            Path(self.mc_dir).mkdir(parents=True, exist_ok=True)

            current_max = 100

            def _set_max(val: int) -> None:
                nonlocal current_max
                current_max = max(1, val)

            callbacks = {
                "setStatus": lambda text: self.status_update.emit(text),
                "setProgress": lambda val: self.progress_update.emit(val, current_max),
                "setMax": _set_max,
            }

            launch_id = mc_version

            if not modded or loader == "Vanilla":
                self.status_update.emit(f"Preparing Minecraft {mc_version} (Vanilla)...")
                mclib.install.install_minecraft_version(mc_version, self.mc_dir, callback=callbacks)
            elif loader == "Fabric":
                existing = self._find_loader_version("fabric-loader", mc_version)
                if existing != mc_version:
                    launch_id = existing
                    self.status_update.emit(f"Using installed {launch_id}...")
                else:
                    self.status_update.emit(f"Installing Fabric for {mc_version}...")
                    mclib.fabric.install_fabric(mc_version, self.mc_dir, callback=callbacks)
                    launch_id = self._find_loader_version("fabric-loader", mc_version)
            elif loader == "Forge":
                existing = self._find_loader_version("forge", mc_version)
                if existing != mc_version:
                    launch_id = existing
                    self.status_update.emit(f"Using installed {launch_id}...")
                else:
                    self.status_update.emit(f"Finding Forge for {mc_version}...")
                    forge_ver = mclib.forge.find_forge_version(mc_version)
                    if not forge_ver:
                        raise RuntimeError(f"No Forge build available for {mc_version}.")
                    self.status_update.emit(f"Installing Forge {forge_ver}...")
                    mclib.forge.install_forge_version(forge_ver, self.mc_dir, callback=callbacks)
                    launch_id = self._find_loader_version("forge", mc_version)
            elif loader == "NeoForge":
                existing = self._find_loader_version("neoforge", mc_version)
                if existing != mc_version:
                    launch_id = existing
                    self.status_update.emit(f"Using installed {launch_id}...")
                else:
                    self.status_update.emit(f"Finding NeoForge for {mc_version}...")
                    neoforge_versions = mclib.neoforge.get_versions()
                    prefix = mc_version.split(".", 1)[1] if "." in mc_version else mc_version
                    match = next((v for v in neoforge_versions if v.startswith(prefix)), None)
                    if not match:
                        raise RuntimeError(f"No NeoForge build available for {mc_version}.")
                    mclib.neoforge.install_neoforge_version(match, self.mc_dir, callback=callbacks)
                    launch_id = self._find_loader_version("neoforge", mc_version)

            if self.account.get("signed_in"):
                self.status_update.emit("Verifying online session token...")
                acct = refresh_account_if_needed(self.account)
                self.account_refreshed.emit(acct)
                username = acct["name"]
                player_uuid = acct["uuid"]
                token = acct["access_token"]
                user_type = "msa"
            else:
                username = self.account.get("name") or "Player"
                player_uuid = str(uuid.uuid3(uuid.NAMESPACE_DNS, username))
                token = "0"
                user_type = "legacy"

            options: dict[str, Any] = {
                "username": username,
                "uuid": player_uuid,
                "token": token,
                "userType": user_type,
                "jvmArguments": [f"-Xmx{ram_mb}M", f"-Xms{min(1024, ram_mb)}M"],
            }

            self.status_update.emit(f"Launching {launch_id}...")
            cmd = mclib.command.get_minecraft_command(launch_id, self.mc_dir, options)
            creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            subprocess.Popen(cmd, cwd=self.mc_dir, creationflags=creation_flags)

            self.progress_update.emit(current_max, current_max)
            mode_note = "Online (Servers Enabled)" if user_type == "msa" else "Offline Mode"
            self.launched.emit(f"Running {launch_id} as {username} — {mode_note}.")
        except Exception as exc:
            self.failed.emit(str(exc))

    def _find_loader_version(self, keyword: str, mc_version: str) -> str:
        installed = mclib.utils.get_installed_versions(self.mc_dir)
        for v in reversed(installed):
            vid = v["id"]
            if keyword in vid.lower() and mc_version in vid:
                return vid
        return mc_version