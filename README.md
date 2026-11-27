# Mobile MA Bridge

Unofficial. Mobile MA is an independent app for Music Assistant and is not
affiliated with the Music Assistant project or the Open Home Foundation.

The bridge forwards player changes from your Music Assistant server to Apple's
push service, so the lock-screen session of Mobile MA (iOS 27) stays current
while the app is asleep. It runs next to your server, either as a Home
Assistant app (add-on) or as a Docker container. One bridge serves one Music
Assistant server.

You need an iPhone or iPad with iOS 27, Mobile MA 4.9 or later with Mobile MA
Unlimited, and your own Music Assistant server. The full step-by-step guide in
nine languages: https://www.mobile-ma.app/en/remote-session/

## Home Assistant app (add-on)

1. Settings › Apps (called Add-ons before 2026.2) › store › ⋮ › Repositories: add
   `https://github.com/apps4selfhosted/mobile-ma-bridge`.
2. Install **Mobile MA Bridge**, fill in the Music Assistant URL and token on
   the Configuration tab, start it.
3. In Mobile MA, open Settings › Remote Session, switch it on and tap
   **Search for Bridge**. If nothing is found, enter
   `http://<Home Assistant IP>:8090` by hand.

Details: [mobile_ma_bridge/DOCS.md](mobile_ma_bridge/DOCS.md).

## Docker Compose

```bash
git clone https://github.com/apps4selfhosted/mobile-ma-bridge.git && cd mobile-ma-bridge
cp .env.example .env        # set MA_URL and MA_TOKEN
docker compose up -d --build
docker compose logs -f
```

Then open Settings › Remote Session in Mobile MA, switch it on and tap
**Search for Bridge**. If nothing is found, enter `http://<Docker host>:8090`
by hand.

| Variable | Required | Meaning |
|---|---|---|
| `MA_URL` | yes | Music Assistant as seen from the container, e.g. `http://192.168.1.10:8095` |
| `MA_TOKEN` | yes | Long-lived access token from the Music Assistant settings |
| `LOG_LEVEL` | no | `DEBUG`, `INFO` (default), `WARNING`, `ERROR` |
| `RELAY_APNS_ENV` | no | `sandbox` only for development builds installed from Xcode |
| `LOCAL_PLAYER_ID` | no | Player id of the iPhone's own player, never starts a session |
| `CHANNEL_ID`, `CHANNEL_SECRET` | no | Fixed relay channel; by default the bridge creates one and keeps it in `/data` |

The named volume `bridge-data` holds the relay channel and the registered
sessions. Keep it when you update the container.

## What to expect

- With the app asleep, Apple delivers a change within about 20 seconds,
  sometimes only after up to 3 minutes. With the app open it is immediate.
- Artwork and controls away from home need a Music Assistant address that is
  reachable from outside your network.
- Port 8090 is for your home network. Do not forward it to the internet.

Privacy and troubleshooting are covered in
[mobile_ma_bridge/DOCS.md](mobile_ma_bridge/DOCS.md).
