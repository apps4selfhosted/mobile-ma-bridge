# Mobile MA Bridge

Unofficial. Mobile MA is an independent app for Music Assistant and is not
affiliated with the Music Assistant project or the Open Home Foundation.

Don't have the app yet? [Mobile MA on the App Store](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-docs&mt=8),
for iPhone, iPad, Mac and Apple TV, free with Unlimited as a one-time purchase.

## What it does

On iOS 27, Mobile MA can show the Music Assistant player you control as a
system session on the lock screen and in Control Center. iOS freezes the app
shortly after you put the phone away, and from then on only a push from Apple can refresh that session.

Music Assistant cannot send Apple pushes. This bridge listens to your Music
Assistant server and forwards title, playback state and the speaker list to a
push relay, which hands them to Apple.

```
Music Assistant ──events──▶ Bridge ──HTTPS──▶ Push relay ──▶ Apple ──▶ iPhone
                              ▲
                              └── Mobile MA registers its push tokens (LAN)
```

## What you need

- An iPhone or iPad with iOS 27 and Mobile MA 4.9 or later
- Mobile MA Unlimited (Remote Session is an Unlimited feature)
- Your own Music Assistant server

The full step-by-step guide in nine languages:
https://www.mobile-ma.app/en/remote-session/

## Setup

### 1. Create a token in Music Assistant

Open Music Assistant, go to Settings › Users and create a long-lived access
token. Copy it. A separate user for the bridge is a good idea. The bridge only
reads players and queues.

### 2. Configure and start the bridge

Open the **Configuration** tab of this app and enter:

- **Music Assistant URL**: for example `http://192.168.1.10:8095`. If Music
  Assistant runs as an app on the same machine, use the IP address of your
  Home Assistant host.
- **Music Assistant token**: the token from step 1.

Save, start the app and select **Open Web UI**. The page shows the bridge
status: "Music Assistant: connected" means the bridge reached your server.
Switch on **Show in sidebar** on the Info tab to keep the page in the sidebar
as **Mobile MA**. In the **Log** tab, `MA verbunden` means the bridge reached
your server; if `MA-Verbindung: … neuer Versuch` follows, the token was
rejected.

### 3. Connect Mobile MA

On your iPhone, open Mobile MA › Settings › **Remote Session** and switch it
on. Tap **Search for Bridge**. Mobile MA asks the machine your Music Assistant
server runs on and picks up the bridge if it belongs to that server.

Nothing found? The bridge probably runs on a different machine than Music
Assistant. Enter its address by hand: `http://<Home Assistant IP>:8090`.

### 4. Try it

Start playback on one of your players, then lock the iPhone. The player shows
up on the Lock Screen and in Control Center. Skip a track from somewhere else: the Lock Screen follows without you opening the app.

The bridge creates its relay channel on first start and keeps it in the
add-on's data folder. There is nothing to copy by hand.

## Good to know

- **One bridge per server, one device per bridge.** Run a second instance for a
  second server. The bridge keeps the card current on the device on which
  Mobile MA was opened last.
- **Switching off Remote Session** in Mobile MA signs the device off: the
  bridge forgets its push tokens and stops sending until you switch it on
  again.
- **The Live Activity** is Mobile MA's own card on the Lock Screen and in the
  Dynamic Island. With Mobile MA 5.1 the bridge opens one for every player that
  starts, up to three at once, updates it, and closes it 15 minutes after that
  player stops. A group is one card. A fourth player takes the place of the card
  that has been paused longest.
  Swipe it away and it stays away until playback has paused for 15 minutes. It
  does not appear for playback on the iPhone itself. Switch it off in
  Mobile MA › Settings › Playback.
- **Tap “Allow” on the first two cards.** iOS asks on the Lock Screen whether
  Mobile MA may show Live Activities: “Allow” the first time, “Always Allow”
  the second time. Until you answer, iOS keeps the card as it was opened and
  does not let the bridge update or close it. After that it never asks again.
- **The Live Activity needs your home network when it opens.** iOS gives
  Mobile MA a new push token for each card, and the app hands it to the bridge
  directly. Away from home without a VPN the card may open but then stops
  updating.
- **Delivery is up to Apple.** With the app asleep, a change usually shows up
  within 20 seconds, sometimes only after up to 3 minutes. With the app open it
  is immediate.
- **Artwork and controls away from home** need a Music Assistant address that
  is reachable from outside your network. Without one, title and artist still
  arrive through the push; artwork stays as it was.
- **Port 8090 is meant for your home network.** Do not forward it to the
  internet. It accepts push tokens from the app and has no login. Anyone in your
  home network can open the status page and see what is playing.

## Privacy

The bridge sends the following to the push relay for every visible change:
title, artist, album, duration and position, the playback state with a
timestamp, the name, type, volume level, volume capability and Music Assistant
ID of each speaker in the session, a session ID derived from your server's ID,
and the artwork reference. For the Live Activity it also sends whether the
track is a favorite and a thumbnail of the artwork (up to 1.5 KB), which the
bridge loads from your Music Assistant server or, for artwork hosted
elsewhere, from its web address. The relay passes this
on to Apple's push service and does not store it. What the relay stores is the
push token of your device together with the bridge's channel id.

Your Music Assistant token never leaves the bridge.

## Troubleshooting

| Log line | Meaning |
|---|---|
| `MA_URL und MA_TOKEN sind Pflicht` | Configuration is incomplete. |
| `MA-Verbindung: … neuer Versuch` | Server not reachable, or the token was rejected. |
| `relay register … → 400` | The push relay did not accept the registration. |
| `Karte start … → 202, Geräte 1` | The Live Activity was opened. `Geräte 0` means no device is registered for it. `Karte update` and `Karte end` follow; `player=` says which card. |
| `push update … → 202` | A push was handed to the relay. |
| `Relay kennt den Kanal nicht mehr` | The relay dropped the channel; open Mobile MA once so it registers again. |

The page behind **Open Web UI** (also at `http://<Home Assistant IP>:8090/`)
shows whether the bridge is connected and how many sessions it serves;
`/healthz` returns the same as JSON.
