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

The full step-by-step guide in 13 languages:
https://www.mobile-ma.app/en/remote-session/

## Setup

### 1. Create a token in Music Assistant

Open Music Assistant, go to Settings › Users and create a long-lived access
token for the user you sign in with in Mobile MA. Copy it. Favorites belong to
each Music Assistant user: the heart on the Live Activity and on the status
page shows and changes the favorites of the token's user. With a token of
another user, the heart can show a different state than the app. Apart from
favorites, the bridge only reads players and queues for the Lock Screen.

For alarms the token must belong to an **administrator** or a **service
account**: the bridge plays an alarm on behalf of the user who set it, and
Music Assistant allows that only to these two roles. With any other token the
bridge works as before, only alarms are not available.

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
  starts, up to three at once, updates it, and closes it about one minute after
  that player stops or five minutes after it is paused. The Remote Session on
  the Lock Screen follows the same times. A group is one card. A fourth player
  takes the place of the card that has been paused longest.
  Swipe it away while music is playing and it stays away until that player has
  been quiet for 15 minutes. If you swipe it away while the player is paused or
  stopped, a new card can open the next time it plays. It
  does not appear for playback on the iPhone itself. Switch it off in
  Mobile MA › Settings › Playback.
- **No connection, no card.** If the bridge loses Music Assistant for more than
  two minutes, it closes the cards instead of showing an old state. They come
  back when the connection is back and music is playing.
- **Not at home, no card.** In the **Configuration** tab, switch on **Show
  unused optional configuration options** and enter your person under **Your
  person in Home Assistant**. When Home Assistant reports that you are not
  at home, the bridge closes the cards about a minute later and opens no new
  ones until you are back. About a minute after Home Assistant reports you at
  home again, players that are still playing get their card back. If you were
  away for more than five minutes, that includes cards you or the app closed
  earlier. How soon the bridge reacts depends on how
  quickly Home Assistant notices that you left or came back. The bridge never contacts your iPhone for
  this, so it costs no battery. If Home Assistant does not answer or does not
  know where you are, the last known answer counts for 30 minutes. After that
  the bridge behaves as if you were at home. With Docker, set `HA_URL`, `HA_TOKEN` and `HA_PERSON`.
  Without Home Assistant, a card stays while music is playing at home.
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
  internet. It accepts push tokens from the app. The app identifies itself
  with a device secret, alarms only with its Music Assistant sign-in. The
  status page and `/healthz` have no login: anyone in your home network can
  open the status page and see what is playing. Alarm times are only shown
  when you open the page from Home Assistant (**Open Web UI** or the sidebar).
- **The status page follows Home Assistant.** Opened from Home Assistant, it
  uses the light or dark mode of your Home Assistant profile (Light, Dark, or
  Auto, which follows your device) and the language set in Home Assistant
  (your profile first), not the language of your phone or browser. On port
  8090 it follows the light or dark mode and the language of your browser. It
  speaks every language of the app: English, German, Spanish, French, Czech,
  Italian, Dutch, Polish, Portuguese (Brazil and Portugal), Swedish, Danish,
  Arabic and Japanese; other languages show English.

## Alarms

Mobile MA can keep its alarms on the bridge, so they go off even when no
iPhone or iPad is awake. You set them in the app; the bridge stores them and
starts them on time.

- **What happens at the alarm time:** the bridge switches the player on if it
  is off, sets the start volume, starts the playlist, album, radio station or
  favorite tracks, and raises the volume step by step up to the target if the
  alarm asks for it. A group is started like any other player. If switching
  the player on takes longer than usual (for example behind a smart plug), the
  bridge starts the music anyway; Music Assistant switches the player on when
  it starts playing.
- **Changing the volume yourself, or pausing, ends the slow rise.** The music
  keeps playing.
- **Who sees what:** every Music Assistant user only sees and changes their own
  alarms in the app. The status page in Home Assistant lists all alarms of the
  bridge, read-only, with player, music, volume, the next time and the last
  result; who set an alarm is shown when more than one user has alarms. Music
  plays as the user who set the alarm (favorites, recently played). If the user
  may only use some players, the alarm can only use those. Right before an
  alarm goes off, the bridge checks again that the user still exists, is
  enabled and may use the player; otherwise the alarm fails.
- **Requirements:** Music Assistant 2.10 or later, and a bridge token of an
  administrator or a service account (see step 1). The bridge checks both when
  it connects. If one is missing, the app says so.
- **Bridge switched off:** an alarm that was due while the bridge was off is
  caught up if it is at most 10 minutes late. Later than that it is marked as
  missed, or as failed if the bridge was running but could not reach Music
  Assistant. An alarm never goes off twice, also not after a restart.
- **Time zones and daylight saving:** each alarm keeps the time zone of the
  device it was set on. On the night the clocks go forward, an alarm in the
  skipped hour goes off at the first minute after it; when they go back, it
  goes off once, at the first of the two times.
- The status page shows how many alarms are active. Opened through Home
  Assistant, it also shows the next one.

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

If you enter a person, the bridge reads that person's state (at home, not at
home) from your Home Assistant every 30 seconds and sends it nowhere. While you
are away, it stores the time you left in its own state file, so that a restart
does not open cards. The file never contains where you are. The status page
shows it only when opened from Home Assistant. The bridge's log notes when you
leave and come back, so check the log before you share it. To find the person,
the bridge reads the list of entities when it starts. If the person is not
found or was renamed, it reads the list again every five minutes, and the log
lists the IDs of the persons in your Home Assistant.

For alarms, the app sends its Music Assistant sign-in with each request. The
bridge only passes it to your own Music Assistant server to check who is
asking, keeps the result for five minutes in memory (a rejected sign-in for
30 seconds) and never stores or logs it. The alarms themselves (time, days, time zone, player, what to play, volume,
your Music Assistant user id and name, and the result of the last alarm) are
stored in `/data/alarms.json` on the bridge and go nowhere else. Of the device
secret, the bridge only stores a fingerprint (a SHA-256 hash) in
`/data/state.json`.

## Troubleshooting

| Log line | Meaning |
|---|---|
| `MA_URL und MA_TOKEN sind Pflicht` | Configuration is incomplete. |
| `MA-Verbindung: … neuer Versuch` | Server not reachable, or the token was rejected. |
| `relay register … → 400` | The push relay did not accept the registration. |
| `Karte start … → 202, Geräte 1` | The Live Activity was opened. `Geräte 0` means no device is registered for it. `Karte update` and `Karte end` follow; `player=` says which card. |
| `Karte beenden: …` | The bridge closes a card and says why: `gestoppt` (stopped), `Pause` (paused), `nicht zu Hause` (not at home), `keine Verbindung zu Music Assistant` (no connection). |
| `Person … nicht (eindeutig) gefunden` | The person in the configuration does not exist or the name fits several. The line lists the ones that exist. |
| `push update … → 202` | A push was handed to the relay. |
| `Relay kennt den Kanal nicht mehr` | The relay dropped the channel; open Mobile MA once so it registers again. |
| `Brückennutzer: Rolle …` | The role of the bridge's Music Assistant user. Alarms need `admin` or `service`. |
| `Wecker … → ok` | An alarm went off. `failed` says why in brackets, `missed` means the bridge was off. |
| `Merker nicht gespeichert` | `/data/alarms.json` could not be written. The alarm still goes off, but after a restart within 10 minutes it could go off a second time. |
| `Wecker gerade nicht lesbar` | `/data/alarms.json` exists but could not be read. The bridge leaves it untouched, starts no alarms and tries again every few seconds. |
| `Anmeldung abgelehnt` | A second device sent a different device secret without a valid Music Assistant sign-in of a user who may control players. |

The page behind **Open Web UI** (also at `http://<Home Assistant IP>:8090/`)
shows whether the bridge is connected and how many sessions it serves.
`/healthz` returns the version, the server id, whether the bridge is connected
and whether alarms are available, as JSON.
