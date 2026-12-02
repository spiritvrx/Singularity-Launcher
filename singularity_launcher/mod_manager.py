from __future__ import annotations

import json
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import minecraft_launcher_lib as mclib
import requests
from PySide6.QtCore import QThread, Signal

MODRINTH_API = "https://api.modrinth.com/v2"
CF_API = "https://api.curseforge.com/v1"
HEADERS = {"User-Agent": "SingularityLauncher/3.0 (contact@singularity.local)"}

CF_LOADER_MAP = {
    "forge": 1,
    "fabric": 4,
    "neoforge": 6,
}


class CombinedSearchWorker(QThread):
    results_ready = Signal(list)
    error_occurred = Signal(str)

    def __init__(
        self,
        query: str,
        mc_version: str,
        loader: str,
        project_type: str = "mod",
    ) -> None:
        super().__init__()
        self.query = query.strip()
        self.mc_version = mc_version
        self.loader = loader.lower()
        self.project_type = project_type

    def run(self) -> None:
        combined: list[dict[str, Any]] = []
        errors: list[str] = []

        try:
            facets: list[list[str]] = [[f"project_type:{self.project_type}"]]
            if self.mc_version and self.project_type == "mod":
                facets.append([f"versions:{self.mc_version}"])
            if self.loader and self.project_type == "mod":
                facets.append([f"categories:{self.loader}"])

            r = requests.get(
                f"{MODRINTH_API}/search",
                params={
                    "query": self.query,
                    "facets": json.dumps(facets),
                    "limit": 20,
                    "index": "relevance" if self.query else "downloads",
                },
                headers=HEADERS,
                timeout=15,
            )
            r.raise_for_status()
            for hit in r.json().get("hits", []):
                combined.append(
                    {
                        "source": "Modrinth",
                        "project_id": hit.get("project_id", ""),
                        "title": hit.get("title", "Unknown"),
                        "author": hit.get("author", "Unknown"),
                        "description": hit.get("description", ""),
                        "downloads": int(hit.get("downloads", 0)),
                        "icon_url": hit.get("icon_url", ""),
                    }
                )
        except Exception as exc:
            errors.append(f"Modrinth: {exc}")

        cf_key = os.getenv("CURSEFORGE_API_KEY", "").strip()
        if cf_key:
            try:
                params: dict[str, Any] = {
                    "gameId": 432,
                    "classId": 4471 if self.project_type == "modpack" else 6,
                    "searchFilter": self.query,
                    "pageSize": 15,
                    "sortField": 2 if not self.query else 1,
                    "sortOrder": "desc",
                }
                if self.mc_version and self.project_type == "mod":
                    params["gameVersion"] = self.mc_version
                if self.loader in CF_LOADER_MAP and self.project_type == "mod":
                    params["modLoaderType"] = CF_LOADER_MAP[self.loader]

                cr = requests.get(
                    f"{CF_API}/mods/search",
                    params=params,
                    headers={"x-api-key": cf_key, **HEADERS},
                    timeout=15,
                )
                cr.raise_for_status()
                for m in cr.json().get("data", []):
                    authors = m.get("authors") or []
                    logo = m.get("logo") or {}
                    combined.append(
                        {
                            "source": "Forge/CF",
                            "project_id": str(m.get("id", "")),
                            "title": m.get("name", "Unknown"),
                            "author": authors[0].get("name", "Forge") if authors else "Forge",
                            "description": m.get("summary", ""),
                            "downloads": int(m.get("downloadCount", 0)),
                            "icon_url": logo.get("url", ""),
                        }
                    )
            except Exception as exc:
                errors.append(f"Forge/CF: {exc}")

        if not combined and errors:
            self.error_occurred.emit(" | ".join(errors))
            return

        self.results_ready.emit(combined)


class IconBatchWorker(QThread):
    icon_loaded = Signal(str, bytes)

    def __init__(self, items: list[tuple[str, str]]) -> None:
        super().__init__()
        self.items = items

    def run(self) -> None:
        for key, url in self.items:
            if self.isInterruptionRequested() or not url:
                continue
            try:
                r = requests.get(url, headers=HEADERS, timeout=7)
                if r.status_code == 200 and r.content:
                    self.icon_loaded.emit(key, r.content)
            except Exception:
                continue


class ModInstallWorker(QThread):
    progress = Signal(str)
    finished_install = Signal(list)
    error_occurred = Signal(str)

    def __init__(
        self,
        item: dict[str, Any],
        mc_version: str,
        loader: str,
        mods_dir: Path,
    ) -> None:
        super().__init__()
        self.item = item
        self.mc_version = mc_version
        self.loader = loader.lower()
        self.mods_dir = mods_dir
        self._visited: set[str] = set()
        self._installed: list[str] = []

    def run(self) -> None:
        try:
            self.mods_dir.mkdir(parents=True, exist_ok=True)
            source = self.item.get("source", "Modrinth")
            pid = self.item["project_id"]
            title = self.item["title"]

            if source == "Forge/CF":
                self._install_curseforge_mod(int(pid), title)
            else:
                self._install_modrinth_recursive(pid, title)

            self.finished_install.emit(self._installed)
        except Exception as exc:
            self.error_occurred.emit(str(exc))

    def _install_modrinth_recursive(
        self, project_id: str, label: str, specific_version_id: str | None = None
    ) -> None:
        if project_id in self._visited:
            return
        self._visited.add(project_id)

        self.progress.emit(f"Resolving {label} ({self.loader}, {self.mc_version})...")
        if specific_version_id:
            vr = requests.get(f"{MODRINTH_API}/version/{specific_version_id}", headers=HEADERS, timeout=15)
            vr.raise_for_status()
            ver = vr.json()
        else:
            r = requests.get(
                f"{MODRINTH_API}/project/{project_id}/version",
                params={
                    "loaders": json.dumps([self.loader]),
                    "game_versions": json.dumps([self.mc_version]),
                },
                headers=HEADERS,
                timeout=15,
            )
            r.raise_for_status()
            versions = r.json()
            if not versions:
                raise RuntimeError(
                    f"No {self.loader.capitalize()} build of '{label}' for {self.mc_version}."
                )
            ver = versions[0]

        for dep in ver.get("dependencies", []):
            if dep.get("dependency_type") != "required":
                continue
            dep_pid = dep.get("project_id")
            dep_vid = dep.get("version_id")
            if not dep_pid and dep_vid:
                dr = requests.get(f"{MODRINTH_API}/version/{dep_vid}", headers=HEADERS, timeout=15)
                if dr.status_code == 200:
                    dep_pid = dr.json().get("project_id")
            if dep_pid and dep_pid not in self._visited:
                dep_title = self._modrinth_title(dep_pid)
                self.progress.emit(f"Installing dependency: {dep_title}")
                self._install_modrinth_recursive(dep_pid, dep_title, dep_vid)

        files = ver.get("files", [])
        if not files:
            raise RuntimeError(f"No file found for {label}.")
        primary = next((f for f in files if f.get("primary")), files[0])
        filename = primary["filename"]
        dest = self.mods_dir / filename
        if not dest.exists():
            self.progress.emit(f"Downloading {filename}...")
            with requests.get(primary["url"], headers=HEADERS, stream=True, timeout=30) as dl:
                dl.raise_for_status()
                with open(dest, "wb") as fh:
                    for chunk in dl.iter_content(chunk_size=65536):
                        if chunk:
                            fh.write(chunk)
        self._installed.append(filename)

    def _modrinth_title(self, pid: str) -> str:
        try:
            r = requests.get(f"{MODRINTH_API}/project/{pid}", headers=HEADERS, timeout=10)
            if r.status_code == 200:
                return r.json().get("title", pid)
        except Exception:
            pass
        return pid

    def _install_curseforge_mod(self, mod_id: int, title: str) -> None:
        cf_key = os.getenv("CURSEFORGE_API_KEY", "").strip()
        if not cf_key:
            raise RuntimeError("Set CURSEFORGE_API_KEY to install Forge/CurseForge mods.")
        headers = {"x-api-key": cf_key, **HEADERS}
        params: dict[str, Any] = {"gameVersion": self.mc_version}
        if self.loader in CF_LOADER_MAP:
            params["modLoaderType"] = CF_LOADER_MAP[self.loader]

        self.progress.emit(f"Fetching Forge file for {title}...")
        r = requests.get(f"{CF_API}/mods/{mod_id}/files", params=params, headers=headers, timeout=15)
        r.raise_for_status()
        files = r.json().get("data", [])
        if not files:
            raise RuntimeError(f"No Forge file found for {title} on {self.mc_version}.")

        chosen = files[0]
        for dep in chosen.get("dependencies", []):
            if dep.get("relationType") == 3 and dep.get("modId"):
                self.progress.emit(f"Installing Forge dependency ID {dep['modId']}...")
                self._install_curseforge_mod(int(dep["modId"]), f"Mod {dep['modId']}")

        dl_url = chosen.get("downloadUrl")
        if not dl_url:
            ur = requests.get(
                f"{CF_API}/mods/{mod_id}/files/{chosen['id']}/download-url",
                headers=headers,
                timeout=15,
            )
            ur.raise_for_status()
            dl_url = ur.json().get("data")
        if not dl_url:
            raise RuntimeError(f"Download disabled by author for {title}.")

        filename = chosen.get("fileName", f"{title}.jar")
        dest = self.mods_dir / filename
        if not dest.exists():
            self.progress.emit(f"Downloading {filename}...")
            with requests.get(dl_url, headers=HEADERS, stream=True, timeout=30) as dl:
                dl.raise_for_status()
                with open(dest, "wb") as fh:
                    for chunk in dl.iter_content(chunk_size=65536):
                        if chunk:
                            fh.write(chunk)
        self._installed.append(filename)


class ModpackInstallWorker(QThread):
    progress = Signal(str)
    finished_pack = Signal(dict)
    error_occurred = Signal(str)

    def __init__(
        self,
        mc_dir: str,
        project_id: str | None = None,
        pack_title: str = "Modpack",
        local_archive_path: Path | None = None,
    ) -> None:
        super().__init__()
        self.mc_dir = mc_dir
        self.project_id = project_id
        self.pack_title = pack_title
        self.local_archive_path = local_archive_path

    def run(self) -> None:
        try:
            Path(self.mc_dir).mkdir(parents=True, exist_ok=True)
            if self.local_archive_path:
                if self.local_archive_path.suffix.lower() == ".mrpack":
                    prof = self._install_mrpack(self.local_archive_path)
                else:
                    prof = self._install_forge_zip(self.local_archive_path)
                self.finished_pack.emit(prof)
                return

            r = requests.get(
                f"{MODRINTH_API}/project/{self.project_id}/version",
                headers=HEADERS,
                timeout=15,
            )
            r.raise_for_status()
            versions = r.json()
            if not versions:
                raise RuntimeError("No modpack versions found.")
            latest = versions[0]
            files = latest.get("files", [])
            primary = next((f for f in files if f.get("primary")), files[0])

            with tempfile.TemporaryDirectory() as tmpdir:
                mrpack_path = Path(tmpdir) / primary["filename"]
                self.progress.emit(f"Downloading {primary['filename']}...")
                with requests.get(primary["url"], headers=HEADERS, stream=True, timeout=60) as dl:
                    dl.raise_for_status()
                    with open(mrpack_path, "wb") as fh:
                        for chunk in dl.iter_content(chunk_size=65536):
                            if chunk:
                                fh.write(chunk)
                self.finished_pack.emit(self._install_mrpack(mrpack_path))
        except Exception as exc:
            self.error_occurred.emit(str(exc))

    def _install_mrpack(self, mrpack_path: Path) -> dict[str, Any]:
        info = mclib.mrpack.get_mrpack_information(str(mrpack_path))
        callbacks = {
            "setStatus": lambda t: self.progress.emit(t),
            "setProgress": lambda _v: None,
            "setMax": lambda _m: None,
        }
        self.progress.emit(f"Installing '{info['name']}'...")
        mclib.mrpack.install_mrpack(str(mrpack_path), self.mc_dir, callback=callbacks)

        loader = "Fabric"
        mc_ver = info.get("minecraftVersion", "1.21.4")
        with zipfile.ZipFile(mrpack_path, "r") as zf:
            if "modrinth.index.json" in zf.namelist():
                idx = json.loads(zf.read("modrinth.index.json").decode("utf-8"))
                deps = idx.get("dependencies", {})
                if "forge" in deps:
                    loader = "Forge"
                elif "neoforge" in deps:
                    loader = "NeoForge"
                elif "fabric-loader" in deps:
                    loader = "Fabric"
                mc_ver = deps.get("minecraft", mc_ver)

        return {
            "name": info.get("name") or self.pack_title,
            "version": mc_ver,
            "modded": True,
            "loader": loader,
            "ram_mb": 6144,
        }

    def _install_forge_zip(self, zip_path: Path) -> dict[str, Any]:
        self.progress.emit("Extracting Forge / CurseForge modpack...")
        with zipfile.ZipFile(zip_path, "r") as zf:
            if "manifest.json" not in zf.namelist():
                raise RuntimeError("Zip archive missing manifest.json.")
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            mc_info = manifest.get("minecraft", {})
            mc_ver = mc_info.get("version", "1.20.1")
            loader = "Forge"
            for entry in mc_info.get("modLoaders", []):
                lid = entry.get("id", "").lower()
                if "neoforge" in lid:
                    loader = "NeoForge"
                elif "fabric" in lid:
                    loader = "Fabric"
                elif "forge" in lid:
                    loader = "Forge"

            overrides_prefix = manifest.get("overrides", "overrides").rstrip("/") + "/"
            dest_root = Path(self.mc_dir)
            for member in zf.namelist():
                if member.startswith(overrides_prefix) and not member.endswith("/"):
                    rel = member[len(overrides_prefix):]
                    out_file = dest_root / rel
                    out_file.parent.mkdir(parents=True, exist_ok=True)
                    out_file.write_bytes(zf.read(member))

            return {
                "name": manifest.get("name") or zip_path.stem,
                "version": mc_ver,
                "modded": True,
                "loader": loader,
                "ram_mb": 6144,
            }