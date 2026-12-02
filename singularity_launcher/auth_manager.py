from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from PySide6.QtCore import QThread, Signal

AUTHORIZE_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize"
TOKEN_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
SCOPE = "XboxLive.signin offline_access"

DEFAULT_REDIRECT_URI = "https://login.microsoftonline.com/common/oauth2/nativeclient"

CLIENT_ID = ""


def get_auth_config() -> tuple[str, str]:
    client_id = os.getenv("SINGULARITY_MS_CLIENT_ID", "").strip() or CLIENT_ID.strip()
    redirect_uri = os.getenv("SINGULARITY_MS_REDIRECT_URI", "").strip() or DEFAULT_REDIRECT_URI
    if not client_id:
        raise RuntimeError(
            "No Microsoft client ID configured. Register an app in Microsoft Entra "
            "and set SINGULARITY_MS_CLIENT_ID (or CLIENT_ID in auth_manager.py)."
        )
    return client_id, redirect_uri


def start_browser_login() -> tuple[str, str, str]:
    client_id, redirect_uri = get_auth_config()
    state = secrets.token_urlsafe(16)
    code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    code_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )

    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": SCOPE,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    login_url = f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}"
    webbrowser.open(login_url)
    return login_url, state, code_verifier


def parse_auth_code_url(redirect_url: str, expected_state: str) -> str:
    parsed = urllib.parse.urlparse(redirect_url.strip())
    query = urllib.parse.parse_qs(parsed.query)

    if "error" in query:
        desc = query.get("error_description", query["error"])[0]
        raise RuntimeError(f"Microsoft sign-in error: {desc}")

    returned_state = query.get("state", [""])[0]
    if expected_state and returned_state != expected_state:
        raise RuntimeError("State mismatch in redirect URL. Try signing in again.")

    code = query.get("code", [""])[0]
    if not code:
        raise RuntimeError("No 'code' parameter found in the pasted URL.")
    return code


def _exchange_ms_token(payload: dict[str, str]) -> dict[str, Any]:
    payload = {**payload, "scope": SCOPE}
    resp = requests.post(TOKEN_URL, data=payload, timeout=20)
    data = resp.json()
    if resp.status_code != 200 or "access_token" not in data:
        raise RuntimeError(data.get("error_description", data.get("error", "Token exchange failed")))
    return data


def _complete_xbox_and_mc(
    ms_access_token: str,
    ms_refresh_token: str,
    status_cb: Any = None,
) -> dict[str, Any]:
    if status_cb:
        status_cb("Authenticating with Xbox Live...")
    xbl_resp = requests.post(
        "https://user.auth.xboxlive.com/user/authenticate",
        json={
            "Properties": {
                "AuthMethod": "RPS",
                "SiteName": "user.auth.xboxlive.com",
                "RpsTicket": f"d={ms_access_token}",
            },
            "RelyingParty": "http://auth.xboxlive.com",
            "TokenType": "JWT",
        },
        timeout=20,
    )
    xbl_resp.raise_for_status()
    xbl_json = xbl_resp.json()
    xbl_token = xbl_json["Token"]
    user_hash = xbl_json["DisplayClaims"]["xui"][0]["uhs"]

    if status_cb:
        status_cb("Authorizing Xbox Security Token...")
    xsts_resp = requests.post(
        "https://xsts.auth.xboxlive.com/xsts/authorize",
        json={
            "Properties": {
                "SandboxId": "RETAIL",
                "UserTokens": [xbl_token],
            },
            "RelyingParty": "rp://api.minecraftservices.com/",
            "TokenType": "JWT",
        },
        timeout=20,
    )
    if xsts_resp.status_code == 401:
        xerr = xsts_resp.json().get("XErr")
        if xerr == 2148916233:
            raise RuntimeError("This Microsoft account has no Xbox profile. Sign in at xbox.com first.")
        if xerr == 2148916238:
            raise RuntimeError("Account is a child account and requires Xbox family approval.")
    xsts_resp.raise_for_status()
    xsts_token = xsts_resp.json()["Token"]

    if status_cb:
        status_cb("Logging into Minecraft Services...")
    mc_resp = requests.post(
        "https://api.minecraftservices.com/authentication/login_with_xbox",
        json={"identityToken": f"XBL3.0 x={user_hash};{xsts_token}"},
        timeout=20,
    )
    if mc_resp.status_code == 403:
        raise RuntimeError(
            "Minecraft rejected this app registration (403 Invalid app registration). "
            "New Entra apps must be approved by Mojang first: https://aka.ms/mce-reviewappid"
        )
    mc_resp.raise_for_status()
    mc_json = mc_resp.json()
    mc_token = mc_json["access_token"]
    expires_in = int(mc_json.get("expires_in", 86400))

    if status_cb:
        status_cb("Fetching Minecraft profile...")
    prof_resp = requests.get(
        "https://api.minecraftservices.com/minecraft/profile",
        headers={"Authorization": f"Bearer {mc_token}"},
        timeout=20,
    )
    if prof_resp.status_code == 404:
        raise RuntimeError("This Microsoft account does not own Minecraft Java Edition.")
    prof_resp.raise_for_status()
    prof = prof_resp.json()

    return {
        "signed_in": True,
        "name": prof["name"],
        "uuid": prof["id"],
        "access_token": mc_token,
        "refresh_token": ms_refresh_token,
        "expires_at": time.time() + expires_in,
        "source": "Microsoft Browser",
    }


class BrowserLoginCompleteWorker(QThread):
    status_update = Signal(str)
    login_success = Signal(dict)
    login_failed = Signal(str)

    def __init__(self, redirect_url: str, state: str, code_verifier: str) -> None:
        super().__init__()
        self.redirect_url = redirect_url
        self.state = state
        self.code_verifier = code_verifier

    def run(self) -> None:
        try:
            client_id, redirect_uri = get_auth_config()
            self.status_update.emit("Parsing sign-in redirect...")
            auth_code = parse_auth_code_url(self.redirect_url, self.state)

            self.status_update.emit("Exchanging authorization code...")
            ms_tokens = _exchange_ms_token(
                {
                    "client_id": client_id,
                    "grant_type": "authorization_code",
                    "code": auth_code,
                    "redirect_uri": redirect_uri,
                    "code_verifier": self.code_verifier,
                }
            )

            account = _complete_xbox_and_mc(
                ms_tokens["access_token"],
                ms_tokens.get("refresh_token", ""),
                self.status_update.emit,
            )
            self.login_success.emit(account)
        except Exception as exc:
            self.login_failed.emit(str(exc))


OFFICIAL_SOURCE = "Official Launcher"


def _official_accounts_paths() -> list[Path]:
    if os.name == "nt":
        base = Path(os.getenv("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / ".minecraft"
    elif os.uname().sysname == "Darwin":
        base = Path.home() / "Library" / "Application Support" / "minecraft"
    else:
        base = Path.home() / ".minecraft"
    return [
        base / "launcher_accounts_microsoft_store.json",
        base / "launcher_accounts.json",
    ]


def import_official_launcher_account() -> dict[str, Any]:
    """Read the signed-in account from the official launcher's launcher_accounts.json."""
    existing = [p for p in _official_accounts_paths() if p.exists()]
    if not existing:
        raise RuntimeError(
            "Couldn't find the official launcher's accounts file in the .minecraft folder. "
            "Open the official Minecraft launcher, sign in once, then try again."
        )
    path = max(existing, key=lambda p: p.stat().st_mtime)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RuntimeError(f"Couldn't read {path.name}: {exc}") from exc

    accounts = raw.get("accounts") or {}
    active = raw.get("activeAccountLocalId")
    entry = accounts.get(active) if active in accounts else next(iter(accounts.values()), None)
    if not entry:
        raise RuntimeError("No account found. Sign in with the official Minecraft launcher first.")

    token = entry.get("accessToken", "")
    profile = entry.get("minecraftProfile") or {}
    if not token or not profile.get("id"):
        raise RuntimeError(
            "The official launcher has no readable login token (newer versions store it "
            "encrypted). Use Microsoft Sign In instead."
        )

    expires_at = 0.0
    exp_raw = entry.get("accessTokenExpiresAt")
    if exp_raw:
        try:
            expires_at = datetime.fromisoformat(str(exp_raw).replace("Z", "+00:00")).astimezone(
                timezone.utc
            ).timestamp()
        except ValueError:
            expires_at = 0.0
    if expires_at and expires_at < time.time():
        raise RuntimeError(
            "The official launcher's saved login has expired. Open the official launcher "
            "(let it sign in), close it, then try again."
        )

    return {
        "signed_in": True,
        "name": profile.get("name", "Player"),
        "uuid": profile["id"],
        "access_token": token,
        "refresh_token": "",
        "expires_at": expires_at or (time.time() + 3600),
        "source": OFFICIAL_SOURCE,
    }


def refresh_account_if_needed(account: dict[str, Any]) -> dict[str, Any]:
    if not account.get("signed_in"):
        return account
    if account.get("source") == OFFICIAL_SOURCE:
        try:
            return import_official_launcher_account()
        except RuntimeError:
            return account
    expires_at = float(account.get("expires_at", 0))
    if account.get("access_token") and time.time() < (expires_at - 300):
        return account

    refresh_token = account.get("refresh_token")
    if not refresh_token:
        return account

    client_id, redirect_uri = get_auth_config()
    ms_tokens = _exchange_ms_token(
        {
            "client_id": client_id,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "redirect_uri": redirect_uri,
        }
    )
    return _complete_xbox_and_mc(
        ms_tokens["access_token"],
        ms_tokens.get("refresh_token", refresh_token),
    )


def fetch_avatar_bytes(uuid_or_name: str) -> bytes | None:
    try:
        target = uuid_or_name or "Steve"
        r = requests.get(f"https://mc-heads.net/avatar/{target}/64", timeout=8)
        if r.status_code == 200:
            return r.content
    except Exception:
        pass
    return None