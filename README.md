# Mobile MA Bridge

Unofficial. Mobile MA is an independent app for Music Assistant and is not
affiliated with the Music Assistant project or the Open Home Foundation.

[![Add the repository to your Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fapps4selfhosted%2Fmobile-ma-bridge)

![Mobile MA – independent, unofficial app for Music Assistant](images/mobile-ma-banner.png)

## Mobile MA: your music, your server, everywhere

Mobile MA is an independent app for Music Assistant on **iPhone, iPad, Mac and
Apple TV**, with Apple Watch, CarPlay, Siri and widgets. Control every player
and multiroom group, browse your library and stream straight to your iPhone,
at home or on the go. It talks directly to your own
server, no account needed.

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-github&mt=8)

Free on the App Store. Unlimited is a one-time purchase, no subscription.
More at [mobile-ma.app](https://www.mobile-ma.app/en/).

## What the bridge does

The bridge forwards player changes from your Music Assistant server through
our push relay to Apple's push service, so the lock-screen session of Mobile MA (iOS 27) stays current
while the app is asleep. It runs next to your server, either as a Home
Assistant app (add-on) or as a Docker container. One bridge serves one Music
Assistant server. With Mobile MA 5.3 or later it also starts your alarms on time,
even when no iPhone is awake (Music Assistant 2.10 or later, bridge token of
an administrator or a service account). Its status page (Open Web UI in Home Assistant, or
`http://<host>:8090/`) shows whether it reached Music Assistant and whether
the app is paired.

You need an iPhone or iPad with iOS 27, Mobile MA 4.9 or later with Mobile MA
Unlimited, and your own Music Assistant server. The full step-by-step guide in
13 languages: https://www.mobile-ma.app/en/remote-session/

## Home Assistant app (add-on)

1. Select the **Add repository** button above, or go to Settings › Apps
   (called Add-ons before 2026.2) › Install app › ⋮ › Repositories and add
   `https://github.com/apps4selfhosted/mobile-ma-bridge`.
2. Install **Mobile MA Bridge**, fill in the Music Assistant URL and token on
   the Configuration tab, start it.
3. In Mobile MA, open Settings › Remote Session, switch it on and tap
   **Search for Bridge**. If nothing is found, enter
   `http://<Home Assistant IP>:8090` by hand.

Details: [mobile_ma_bridge/DOCS.md](mobile_ma_bridge/DOCS.md).

## Beta channel

The repository also offers a beta of the bridge: **Mobile MA Bridge (Beta)**.
It is a pre-release that gets new features first and may contain bugs. It
works with Mobile MA as before, including the version on the App Store today.
Right now the stable bridge (0.6.0) is newer than the beta (0.5.0), so there
is no reason to switch. You choose the beta by running it in place of
the stable bridge: keep the stable one installed, just stopped, so its
settings stay. Only one of the two may run, both use port 8090, where
Mobile MA looks for the bridge.

Switching to the beta:

1. Install **Mobile MA Bridge (Beta)** and enter the Music Assistant URL and
   token on its Configuration tab. For alarms the token must belong to an
   administrator or a service account.
2. Stop **Mobile MA Bridge** and switch off its Start on boot.
3. Start the beta and tap **Search for Bridge** in Mobile MA › Settings ›
   Remote Session, so the app pairs with it.

Switching back:

1. Stop the beta and switch off its Start on boot.
2. Start **Mobile MA Bridge** again and switch its Start on boot back on.
3. Tap **Search for Bridge** in Mobile MA once more.

Each bridge keeps its own alarms: alarms set with the beta do not go off while
the stable bridge runs, so set them again there. They stay in the beta and go
off again when you switch back to it.

If the beta is not listed in the store, turn on **Advanced mode** in your user
profile, if your Home Assistant version still has it.

Details, including the sidebar and the other settings:
[mobile_ma_bridge_beta/DOCS.md](mobile_ma_bridge_beta/DOCS.md). The Docker
Compose setup below always uses the stable bridge.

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
| `MA_TOKEN` | yes | Long-lived access token from the Music Assistant settings; for alarms of an administrator or a service account |
| `LOG_LEVEL` | no | `DEBUG`, `INFO` (default), `WARNING`, `ERROR` |
| `RELAY_APNS_ENV` | no | `sandbox` only for development builds installed from Xcode |
| `LOCAL_PLAYER_ID` | no | Player id of the iPhone's own player, never starts a session |
| `CHANNEL_ID`, `CHANNEL_SECRET` | no | Fixed relay channel; by default the bridge creates one and keeps it in `/data` |

The named volume `bridge-data` holds the relay channel, the registered
sessions and the alarms. Keep it when you update the container.

## What to expect

- With the app asleep, Apple delivers a change within about 20 seconds,
  sometimes only after up to 3 minutes. With the app open it is immediate.
- Artwork and controls away from home need a Music Assistant address that is
  reachable from outside your network.
- Port 8090 is for your home network. Do not forward it to the internet.

Privacy and troubleshooting are covered in
[mobile_ma_bridge/DOCS.md](mobile_ma_bridge/DOCS.md).
