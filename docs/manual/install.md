# Installing BenchMate in detail

The short version is in [README.md](README.md). This page goes through every way of running BenchMate, what the data folder needs, how to start it by itself, how to put it behind a reverse proxy, how to limit who reaches it, and how to update, back up and restore. The names of variables and ports are in [reference.md](reference.md).

What is checked by the project's own tests and what is common container practice is marked: the *Notes (not tested here)* are standard Podman, Docker and nginx usage that the repository does not run.

Contents

1. [What you need](#1-what-you-need)
2. [Plan the install](#2-plan-the-install)
3. [Run it straight from the folder](#3-run-it-straight-from-the-folder)
4. [Run it as a container](#4-run-it-as-a-container)
5. [Start it by itself](#5-start-it-by-itself)
6. [Keys and secrets](#6-keys-and-secrets)
7. [Behind a reverse proxy](#7-behind-a-reverse-proxy)
8. [Limit who can reach it](#8-limit-who-can-reach-it)
9. [Check that it works](#9-check-that-it-works)
10. [Update](#10-update)
11. [Back up and restore](#11-back-up-and-restore)
12. [Move to another computer](#12-move-to-another-computer)
13. [Remove it](#13-remove-it)

## 1. What you need

- A GaggiMate machine on your home network, switched on at least while you set it up. The firmware lines the app is built for are 1.9.0 and 1.10.0 (shot logs of versions 5 to 8 are read).
- A computer that is on whenever you want the dashboard, the Telegram bot or the automatic shot sync: a Raspberry Pi, a small server, a NAS that can run containers, or a PC. It must reach the machine over the network (a name such as `gaggimate.local`, or the machine's IP address, which is more reliable).
- **Python 3.14** (the only version the project's tests and its image use), with no package to install; or a container engine (Podman or Docker).
- Node.js is optional: the container image has it; without it only the score and diagnosis lines of the Telegram messages are left out.
- A browser on the phone, iPad or computer you will use. There is nothing to install on them.

BenchMate must be the only program that holds a connection to the machine on behalf of this house. The machine accepts three websocket clients and drops the oldest when a fourth comes. Do not run two copies of BenchMate (a test copy beside the real one counts) against the same machine.

## 2. Plan the install

| Decision | The usual answer |
|---|---|
| Where does it run? | One always-on computer. |
| Where do the files live? | One folder for `data/`. It is the only thing you must keep: ratings, beans, milk, gear, profiles, the raw shot archive, settings. |
| Container or plain Python? | A container for a Pi or server (restarts, isolation, one-command update); plain Python for a quick try or a workstation. |
| How do you reach it? | `http://<computer>:8765` on the home network. A reverse proxy and a name of your own are optional. |
| Which AI services? | None, one or several (Gemini, Groq, OmniRoute); each needs a key on the server. |
| Telegram? | Optional; needs a bot token and your chat id on the server. |

## 3. Run it straight from the folder

```bash
git clone https://github.com/pusztaia/bench-mate
cd bench-mate/benchmate
python3 backend/server.py --gaggimate 192.168.1.50 --bind 0.0.0.0
```

- It listens on port 8765 (`--port` changes it). Open `http://<this computer>:8765` from any device on the network.
- `--bind 127.0.0.1` (the default) is for the computer itself only; `--bind 0.0.0.0` opens it to the network. Even then only private networks are let in (see section 8).
- `--gaggimate` is only the first address. Once you type the address in Settings → GaggiMate it is saved in `data/settings.json` and the option is ignored.
- `data/` is created next to `backend/` (`benchmate/data/`). To keep it elsewhere, start the program from a copy of the folder where `data/` is a link, or use a container with a mounted folder; there is no option for a different data folder.
- Stop it with Ctrl+C. Keys are read from environment variables (`GEMINI_API_KEY` and the others in [reference.md](reference.md)) or from files; set them in the shell before starting.

## 4. Run it as a container

The `Dockerfile` in `benchmate/` builds a `python:3.14-slim` image with Node.js, runs as an unprivileged user (uid and gid 1000, no login shell), keeps the code owned by root and writes only to `/app/data`. It exposes 8765 and 8764 and has a health check that asks `/api/status`.

### 4.1 Build

```bash
cd bench-mate/benchmate
podman build -t benchmate .          # or: docker build -t benchmate .
```

### 4.1b Or use the ready-made image

From version 1.6.2 on, GitHub builds the image when a release is tagged (workflow `image.yml`, for `linux/arm64` (Raspberry Pi) and `linux/amd64`) and publishes it as `ghcr.io/pusztaia/bench-mate:<version>` and `:latest`. Then you need no build on the computer:

```bash
podman pull ghcr.io/pusztaia/bench-mate:1.6.2
```

and in the commands below use that name in place of `benchmate`. A stack manager that pulls images (for example Stack UI) updates by pointing at the new tag and pulling. The package must be public to be pulled without a login; that is a one-time setting of the repository's owner on GitHub (the package's page, *Package settings*, *Change visibility*).

### 4.2 Prepare the data folder

Make a folder on the host for the data and give it to uid 1000, because that is the user inside the container:

```bash
mkdir -p /srv/benchmate/data
sudo chown -R 1000:1000 /srv/benchmate/data
```

*Notes (not tested here):* with **rootless Podman** the container's uid 1000 is a sub-id on the host. Either start the container with `--userns=keep-id:uid=1000,gid=1000` (the folder then belongs to your own account when your uid is 1000), or run `podman unshare chown -R 1000:1000 /srv/benchmate/data`. On a system with **SELinux** add `:Z` to the volume. If BenchMate starts but a page says it cannot save, the folder's owner is the first thing to check.

### 4.3 Start it

```bash
podman run -d --name benchmate --restart=unless-stopped \
  -p 8765:8765 \
  -v /srv/benchmate/data:/app/data \
  benchmate
```

- Then open `http://<host>:8765` and set the machine's address in Settings.
- Publish `-p 8764:8764` as well only if you want the machine's own web interface through BenchMate (see [integrations.md](integrations.md)); the port stays closed to use until you switch it on in Settings → GaggiMate.
- The container's output is the app's log. Read it with `podman logs -t benchmate`; every line carries the time it happened.
- Environment variables go in with `-e NAME=value`; the useful ones are `BENCHMATE_ALLOWED_NETS`, `BENCHMATE_TRUSTED_PROXIES`, `BENCHMATE_PUBLIC_URL` and `BENCHMATE_TELEGRAM` (see [reference.md](reference.md)).
- The image shows the version it was built from: pass `-e BENCHMATE_VERSION=1.6.1` (the image tag) if you want the app to call itself an image, as the author's own stack does. Without it the app reports its own version number.

### 4.4 The same with Docker

The same commands work with `docker` in place of `podman`. With Docker the volume's owner is the real uid 1000 on the host, so `chown -R 1000:1000` is enough.

### 4.5 Compose

*Notes (not tested here):* a compose file is the same thing written down:

```yaml
services:
  benchmate:
    image: benchmate
    container_name: benchmate
    restart: unless-stopped
    ports:
      - "8765:8765"
    volumes:
      - /srv/benchmate/data:/app/data
    environment:
      BENCHMATE_ALLOWED_NETS: "192.168.1.0/24"
```

### 4.6 Never two copies

If you start a new container while the old one still runs, both connect to the machine. Stop and remove the old one first (`podman rm -f benchmate`), or give the new one the same name so the engine refuses.

## 5. Start it by itself

- **Container:** `--restart=unless-stopped` (Docker and Podman) restarts it after a crash and after the engine starts again. With rootless Podman also run `loginctl enable-linger <user>` so the engine starts at boot without a login.
- **Podman and systemd:** *(not tested here)* generate a unit and enable it:
  ```bash
  podman generate systemd --new --name benchmate > ~/.config/systemd/user/container-benchmate.service
  systemctl --user enable --now container-benchmate.service
  ```
  Newer Podman versions prefer Quadlet files; use whichever your version documents.
- **Plain Python on Linux:** a systemd service whose `ExecStart` is `/usr/bin/python3 /opt/bench-mate/benchmate/backend/server.py --bind 0.0.0.0`, with `WorkingDirectory=/opt/bench-mate/benchmate`, and the user that owns `benchmate/data/`.
- **Windows:** Task Scheduler, a task at start-up running `python backend\server.py --bind 0.0.0.0` in the `benchmate` folder.

The server keeps its connection to the machine open for as long as the machine answers, and reconnects by itself (first after 5 s, then every 10 s). It does not need to be restarted when you switch the machine off and on.

## 6. Keys and secrets

AI services and the Telegram bot need keys. The rules:

- A key is **never typed into the app, stored in `data/`, shown or returned by the app**. It is read from an environment variable or from a file.
- The default file paths in the image are `/app/secrets/gemini-api-key`, `/app/secrets/groq-api-key`, `/app/secrets/omniroute-api-key`, `/app/secrets/telegram-bot-token` and `/app/secrets/telegram-chat-id`. Another path is named by `BENCHMATE_GEMINI_KEY_FILE`, `BENCHMATE_GROQ_KEY_FILE`, `BENCHMATE_OMNIROUTE_KEY_FILE`, `BENCHMATE_TELEGRAM_TOKEN_FILE` and `BENCHMATE_TELEGRAM_CHAT_ID_FILE`.
- With Podman secrets (*not tested here*):
  ```bash
  printf '%s' 'YOUR-KEY' | podman secret create benchmate-gemini-api-key -
  podman run ... --secret benchmate-gemini-api-key,target=/app/secrets/gemini-api-key,mode=0444 ...
  ```
  Podman mounts a secret read-only; the target path puts it where the app looks. The author's own stack names its secrets `benchmate-gemini-api-key`, `benchmate-groq-api-key`, `benchmate-omniroute-api-key`, `benchmate-telegram-bot-token` and `benchmate-telegram-chat-id`; the names are only a convention.
- With plain files: put the key in a file, mount it read-only (`-v /srv/benchmate/gemini-api-key:/app/secrets/gemini-api-key:ro`), and keep the file readable by uid 1000 only.
- A key in an environment variable (`-e GEMINI_API_KEY=...`) works too, but it is visible in the engine's inspect output; a file is tidier.
- Settings → AI shows whether a key was found for each service, never the key.
- The Google Drive backup needs the ID and secret of your own OAuth client ([how-to.md](how-to.md), *Back up and restore*): the files `/app/secrets/gdrive-client-id` and `/app/secrets/gdrive-client-secret` (or the paths in `BENCHMATE_GDRIVE_CLIENT_ID_FILE` / `BENCHMATE_GDRIVE_CLIENT_SECRET_FILE`), or the variables `GDRIVE_CLIENT_ID` / `GDRIVE_CLIENT_SECRET`. The author's stack names its secrets `benchmate-gdrive-client-id` and `benchmate-gdrive-client-secret`.
- The setup for each service is in [integrations.md](integrations.md).

## 7. Behind a reverse proxy

You do not need a proxy: `http://<host>:8765` on the home network is the normal way. A proxy is for a name of your own, HTTPS inside the house, or a VPN. The app has no login, so do not publish it on the internet through a proxy either; reach it over a VPN.

What the app checks, and so what a proxy must pass on:

- **The `Host` header** must be an IP address or a home-network name (ending `.local`, `.lan`, `.home.arpa`, `.internal`, `.localdomain`). A name of your own (for example `coffee.example.net`) has to be listed in `BENCHMATE_ALLOWED_HOSTS`. Keep the original `Host` through the proxy (`proxy_set_header Host $host`).
- **The client's address.** Only the networks in `BENCHMATE_ALLOWED_NETS` are served. Behind a proxy every request comes from the proxy's address, so list the proxy's network in `BENCHMATE_TRUSTED_PROXIES`; then the address the proxy forwards (`X-Real-IP`, else `X-Forwarded-For`) is the one that is checked.
- **Writes and websockets must come from the page's own address.** A POST or DELETE with an `Origin` that is not the page's host is refused with 403. If the page's address and the `Host` the app sees differ, list the page's origin in `BENCHMATE_ALLOWED_ORIGINS` (for example `https://coffee.example.net`).
- **Live data** is a server-sent stream (`/api/live/stream`): switch response buffering off for it or the Dashboard updates in bursts (nginx: `proxy_buffering off;`).
- **The machine's own interface on port 8764** needs websocket upgrade headers through the proxy (nginx: `proxy_http_version 1.1; proxy_set_header Upgrade $http_upgrade; proxy_set_header Connection "upgrade";`).

An example for nginx (*not tested here*; adapt names and addresses):

```nginx
server {
    listen 443 ssl;
    server_name coffee.example.net;
    # ssl_certificate ... ssl_certificate_key ...
    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_buffering off;
        proxy_read_timeout 300s;
    }
}
```

with, in the container:

```
BENCHMATE_ALLOWED_HOSTS=coffee.example.net
BENCHMATE_TRUSTED_PROXIES=127.0.0.1/32
BENCHMATE_ALLOWED_ORIGINS=https://coffee.example.net
```

If you lock yourself out (a wrong network list), restart the container once with `BENCHMATE_ALLOWED_NETS=any`, fix the list, and restart with the right value.

## 8. Limit who can reach it

- By default every private network may reach the app: `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7` and `fe80::/10`. Anything else gets a refusal.
- Narrow it to what you use: `BENCHMATE_ALLOWED_NETS=192.168.1.0/24,10.8.0.0/24` (the house LAN and a VPN).
- `any` lifts the limit; do not use it on a computer that faces the internet.
- The machine's own interface (port 8764) additionally reaches only machine addresses in `192.168.0.0/16`; `BENCHMATE_PROXY_ALLOWED_NETS` names another range if your machine lives elsewhere.
- Do not forward 8765 or 8764 on the router.

## 9. Check that it works

1. `http://<host>:8765/api/status` answers `{"ok": true, "version": "...", ...}`. A container health check does the same every minute (`podman ps` shows it as healthy or unhealthy).
2. The top bar's GaggiMate lamp is green once the address is right.
3. Settings → AI and Settings → Telegram show their lamps and key lines (see [integrations.md](integrations.md)).
4. Shots shows the history after the first sync.
5. The Info page shows the version, whether the machine answers, and how many shots, coffees and machine profiles are kept.

## 10. Update

1. Take a full backup first (Settings → BenchMate).
2. **Container:** pull the new image (`podman pull ghcr.io/pusztaia/bench-mate:latest`), or pull the repository (`git pull`) and rebuild (`podman build -t benchmate .`), remove the old container and start a new one with the same volume and options. Tag the image with the version (`-t benchmate:1.6.1`) if you want to keep an older one to go back to.
3. **Plain Python:** stop the program, `git pull`, start it again.
4. Reload the page in the browser.
5. The version is under the logo and at the foot of Settings.
6. **Going back:** start the older image (or check out the older tag) with the same data folder. Keep the backup made before the update: it is the safe way back.

Releases are tagged `vX.Y.Z` on GitHub, with a short paragraph per release in `benchmate/CHANGELOG.md`.

## 11. Back up and restore

**Back up the data.** Settings → BenchMate → *Download full backup* makes a ZIP of everything under `data/` on the server, and the browser saves it. It never contains a key (keys are not in `data/`). Do it before an update and from time to time. A plain copy of the stopped `data/` folder is as good. Settings → *Google Drive* can make the same ZIP daily in your own Drive ([how-to.md](how-to.md)); it does not hold `gdrive.json`, so connect again after a restore.

**Restore the data** (by hand):

1. Stop the app (or the container).
2. Unzip the backup next to the data folder: it holds `data/…`. Replace the folder's content.
3. Give it back to the app's user: `chown -R 1000:1000 data`.
4. Start the app.

**The machine's own settings** are separate: Diagnose → Update and backup saves and restores the machine's profiles, settings and machine profiles (see [how-to.md](how-to.md)). Do that before a firmware update.

## 12. Move to another computer

1. Stop the old app and take a full backup.
2. Install the new one (section 3 or 4) and put the backup's `data/` in place with the right owner.
3. Put the keys and environment variables on the new computer.
4. Start it. Settings, shots, ratings, beans and everything else are as they were; the machine address is in `data/settings.json`.
5. Remove the old one, so only one copy talks to the machine.

## 13. Remove it

Stop and remove the container (`podman rm -f benchmate`), delete the image (`podman rmi benchmate`), delete the secrets you created (`podman secret rm ...`) and, only if you do not want the data, the data folder. BenchMate wrote nothing on the machine except what you confirmed in the app.
