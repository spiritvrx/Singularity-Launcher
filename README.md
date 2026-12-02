# Singularity-Launcher
A simple minecraft launcher im making because i want something better than forge or modrinth, something thats mine!
Singularity Launcher

A personal, non-commercial desktop launcher for Minecraft: Java Edition, written in Python with PySide6.

Features
Install and launch Minecraft versions: Vanilla, Fabric, Forge and NeoForge
Multiple profiles with per-profile version, loader and RAM settings
Mod browser and installer (Modrinth, optional CurseForge)
Modpack import (.mrpack and CurseForge zips)
Shareable profile codes
Offline mode for singleplayer and LAN
Microsoft account sign-in for online servers
Microsoft sign-in and privacy

The launcher signs you in with your own Microsoft account so you can play online:

OAuth 2.0 authorization code flow with PKCE (scope XboxLive.signin) through Microsoft Entra
Xbox Live, then XSTS, then the Minecraft Services login_with_xbox endpoint
Your Minecraft profile (username and UUID) is read to start the game

This app has no backend server. It does not collect, store or share your data anywhere except on your own computer. Sign-in tokens are saved locally in singularity_state.json. Keep that file private and never upload it.

Requirements
Python 3.10+
A Minecraft: Java Edition account for online play
bash
pip install PySide6 requests minecraft-launcher-lib
python main.py
Configuration

Sign-in needs a Microsoft Entra app registration (personal accounts, public client). Set your client ID in auth_manager.py (CLIENT_ID) or with the SINGULARITY_MS_CLIENT_ID environment variable.

Status

Hobby project, under active development.
