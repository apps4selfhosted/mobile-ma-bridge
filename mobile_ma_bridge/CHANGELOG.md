# Changelog

## 0.7.2

![Mobile MA – independent, unofficial app for Music Assistant](https://raw.githubusercontent.com/apps4selfhosted/mobile-ma-bridge/main/images/mobile-ma-banner.png)

### Your Music Assistant, everywhere you are: Mobile MA

This bridge is the companion of **Mobile MA**, an independent app for Music Assistant on **iPhone, iPad, Mac, Apple Watch, Apple TV and CarPlay**. You already run the server side. This is what the app adds:

- **A card for every player** on the Lock Screen and in the Dynamic Island: cover, progress and buttons, even when the app is closed. Driven by this bridge (iOS 27, Mobile MA Unlimited).
- **Wake up to music** on your speakers, started by this bridge even while your iPhone is asleep (Mobile MA 5.3 or later, Unlimited).
- **Every room in one list.** Group speakers, save multi-room scenes and start music everywhere with one tap.
- **Away from home without a VPN.** Direct, encrypted WebRTC remote access, no port forwarding.
- **CarPlay with your whole library:** albums, playlists, podcasts, audiobooks and radio, with voice search.
- **Apple Watch and Apple TV:** skip, volume and favorites from your wrist, your library on the big screen.
- **A real Mac app** with sidebar, keyboard shortcuts, widgets and a player in the menu bar.
- **Endless mix:** start from any track, album, artist or playlist, and the queue keeps filling with similar music.
- **Sign in with Home Assistant** on iPhone and iPad.
- **Your library stays on your server.** No account, no third-party tracking. In 13 languages.

**Free on the App Store. Unlimited is a one-time purchase, no subscription, and one purchase covers iPhone, iPad, Mac and Apple TV.**

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-update&mt=8)

### What's new in the bridge

- **Cards return when you come home.** If the app closed a card while you were out, the bridge now opens it again when you are back and that player is still playing. The Remote Session returns too. This needs your person from Home Assistant in the bridge configuration.
- **Not too early, not by accident.** The bridge waits about a minute after you arrive, so your iPhone can join your Wi-Fi first. Cards you swiped away stay away unless you were out for at least five minutes.

Unofficial. Mobile MA is an independent app and is not affiliated with Music Assistant or the Open Home Foundation.

## 0.7.1

![Mobile MA – independent, unofficial app for Music Assistant](https://raw.githubusercontent.com/apps4selfhosted/mobile-ma-bridge/main/images/mobile-ma-banner.png)

### Your Music Assistant, everywhere you are: Mobile MA

This bridge is the companion of **Mobile MA**, an independent app for Music Assistant on **iPhone, iPad, Mac, Apple Watch, Apple TV and CarPlay**. You already run the server side. This is what the app adds:

- **A card for every player** on the Lock Screen and in the Dynamic Island: cover, progress and buttons, even when the app is closed. Driven by this bridge (iOS 27, Mobile MA Unlimited).
- **Wake up to music** on your speakers, started by this bridge even while your iPhone is asleep (Mobile MA 5.3 or later, Unlimited).
- **Every room in one list.** Group speakers, save multi-room scenes and start music everywhere with one tap.
- **Away from home without a VPN.** Direct, encrypted WebRTC remote access, no port forwarding.
- **CarPlay with your whole library:** albums, playlists, podcasts, audiobooks and radio, with voice search.
- **Apple Watch and Apple TV:** skip, volume and favorites from your wrist, your library on the big screen.
- **A real Mac app** with sidebar, keyboard shortcuts, widgets and a player in the menu bar.
- **Endless mix:** start from any track, album, artist or playlist, and the queue keeps filling with similar music.
- **Sign in with Home Assistant** on iPhone and iPad.
- **Your library stays on your server.** No account, no third-party tracking. In 13 languages.

**Free on the App Store. Unlimited is a one-time purchase, no subscription, and one purchase covers iPhone, iPad, Mac and Apple TV.**

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-update&mt=8)

### What's new in the bridge

- **The status page speaks the language of Home Assistant.** Opened from Home Assistant, it now uses the language set there (your profile first) instead of the language of your phone or browser. If the bridge does not speak that language, the page is in English.
- **Calmer status page.** Cover and buttons are no longer redrawn a few seconds after opening when nothing has changed.

Unofficial. Mobile MA is an independent app and is not affiliated with Music Assistant or the Open Home Foundation.

## 0.7.0

![Mobile MA – independent, unofficial app for Music Assistant](https://raw.githubusercontent.com/apps4selfhosted/mobile-ma-bridge/main/images/mobile-ma-banner.png)

### Your Music Assistant, everywhere you are: Mobile MA

This bridge is the companion of **Mobile MA**, an independent app for Music Assistant on **iPhone, iPad, Mac, Apple Watch, Apple TV and CarPlay**. You already run the server side. This is what the app adds:

- **A card for every player** on the Lock Screen and in the Dynamic Island: cover, progress and buttons, even when the app is closed. Driven by this bridge (iOS 27, Mobile MA Unlimited).
- **Wake up to music** on your speakers, started by this bridge even while your iPhone is asleep (Mobile MA 5.3 or later, Unlimited).
- **Every room in one list.** Group speakers, save multi-room scenes and start music everywhere with one tap.
- **Away from home without a VPN.** Direct, encrypted WebRTC remote access, no port forwarding.
- **CarPlay with your whole library:** albums, playlists, podcasts, audiobooks and radio, with voice search.
- **Apple Watch and Apple TV:** skip, volume and favorites from your wrist, your library on the big screen.
- **A real Mac app** with sidebar, keyboard shortcuts, widgets and a player in the menu bar.
- **Endless mix:** start from any track, album, artist or playlist, and the queue keeps filling with similar music.
- **Sign in with Home Assistant** on iPhone and iPad.
- **Your library stays on your server.** No account, no third-party tracking. In 13 languages.

**Free on the App Store. Unlimited is a one-time purchase, no subscription, and one purchase covers iPhone, iPad, Mac and Apple TV.**

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-update&mt=8)

### What's new in the bridge

- **Cards disappear when the music does.** A card on your Lock Screen now closes about one minute after the player stops and five minutes after you pause. Until now it stayed for 15 minutes.
- **No more stale cards.** If the bridge loses Music Assistant for more than two minutes, it closes the cards instead of still showing "playing". When the connection is back and music is playing, the card returns.
- **Not at home, no card (optional).** In the configuration, switch on **Show unused optional configuration options** and enter your person from Home Assistant. When Home Assistant reports that you are not at home, the bridge closes the cards and opens no new ones until you are back. It never contacts your iPhone for this, so it costs no battery. For this, the bridge now asks for access to the Home Assistant API.
- The same rules apply to the Remote Session on the Lock Screen.
- A restart of the bridge no longer starts the waiting time after a stop or a pause over.

Unofficial. Mobile MA is an independent app and is not affiliated with Music Assistant or the Open Home Foundation.

## 0.6.1

![Mobile MA – independent, unofficial app for Music Assistant](https://raw.githubusercontent.com/apps4selfhosted/mobile-ma-bridge/main/images/mobile-ma-banner.png)

### Your Music Assistant, everywhere you are: Mobile MA

This bridge is the companion of **Mobile MA**, an independent app for Music Assistant on **iPhone, iPad, Mac, Apple Watch, Apple TV and CarPlay**. You already run the server side. This is what the app adds:

- **A card for every player** on the Lock Screen and in the Dynamic Island: cover, progress and buttons, even when the app is closed. Driven by this bridge (iOS 27, Mobile MA Unlimited).
- **Wake up to music** on your speakers, started by this bridge even while your iPhone is asleep (Mobile MA 5.3 or later, Unlimited).
- **Every room in one list.** Group speakers, save multi-room scenes and start music everywhere with one tap.
- **Away from home without a VPN.** Direct, encrypted WebRTC remote access, no port forwarding.
- **CarPlay with your whole library:** albums, playlists, podcasts, audiobooks and radio, with voice search.
- **Apple Watch and Apple TV:** skip, volume and favorites from your wrist, your library on the big screen.
- **A real Mac app** with sidebar, keyboard shortcuts, widgets and a player in the menu bar.
- **Endless mix:** start from any track, album, artist or playlist, and the queue keeps filling with similar music.
- **Sign in with Home Assistant** on iPhone and iPad.
- **Your library stays on your server.** No account, no third-party tracking. In 13 languages.

**Free on the App Store. Unlimited is a one-time purchase, no subscription, and one purchase covers iPhone, iPad, Mac and Apple TV.**

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-update&mt=8)

### What's new in the bridge

- **Japanese.** The status page and the add-on options now also speak Japanese. In Home Assistant the page uses the language of your profile, on port 8090 the language of your browser. Links from the Japanese page lead to the English website for now.
- Nothing else changes: Mobile MA works with this bridge exactly as with 0.6.0.

Unofficial. Mobile MA is an independent app and is not affiliated with Music Assistant or the Open Home Foundation.

## 0.6.0

![Mobile MA – independent, unofficial app for Music Assistant](https://raw.githubusercontent.com/apps4selfhosted/mobile-ma-bridge/main/images/mobile-ma-banner.png)

### Your Music Assistant, everywhere you are: Mobile MA

This bridge is the companion of **Mobile MA**, an independent app for Music Assistant on **iPhone, iPad, Mac, Apple Watch, Apple TV and CarPlay**. You already run the server side. This is what the app adds:

- **A card for every player** on the Lock Screen and in the Dynamic Island: cover, progress and buttons, even when the app is closed. Driven by this bridge (iOS 27, Mobile MA Unlimited).
- **Wake up to music** on your speakers, started by this bridge even while your iPhone is asleep (Mobile MA 5.3 or later, Unlimited).
- **Every room in one list.** Group speakers, save multi-room scenes and start music everywhere with one tap.
- **Away from home without a VPN.** Direct, encrypted WebRTC remote access, no port forwarding.
- **CarPlay with your whole library:** albums, playlists, podcasts, audiobooks and radio, with voice search.
- **Apple Watch and Apple TV:** skip, volume and favorites from your wrist, your library on the big screen.
- **A real Mac app** with sidebar, keyboard shortcuts, widgets and a player in the menu bar.
- **Endless mix:** start from any track, album, artist or playlist, and the queue keeps filling with similar music.
- **Sign in with Home Assistant** on iPhone and iPad.
- **Your library stays on your server.** No account, no third-party tracking. In 13 languages.

**Free on the App Store. Unlimited is a one-time purchase, no subscription, and one purchase covers iPhone, iPad, Mac and Apple TV.**

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-update&mt=8)

### What's new in the bridge

- **Light and dark.** Opened from Home Assistant, the status page now follows the appearance of your Home Assistant profile: Light, Dark, or Auto, which follows your device. It switches along as soon as you change it. On port 8090 it follows your browser.
- **Every language of the app.** The status page and the add-on options now speak English, German, Spanish, French, Czech, Italian, Dutch, Polish, Portuguese (Brazil and Portugal), Swedish, Danish and Arabic. In Home Assistant the page uses the language of your profile, on port 8090 the language of your browser. Arabic reads from right to left; the playback buttons keep their order.
- Nothing else changes: Mobile MA works with this bridge exactly as with 0.5.0.

## 0.5.0

![Mobile MA – independent, unofficial app for Music Assistant](https://raw.githubusercontent.com/apps4selfhosted/mobile-ma-bridge/main/images/mobile-ma-banner.png)

### Your Music Assistant, everywhere you are: Mobile MA

This bridge is the companion of **Mobile MA**, an independent app for Music Assistant on **iPhone, iPad, Mac, Apple Watch, Apple TV and CarPlay**. You already run the server side. This is what the app adds:

- **A card for every player** on the Lock Screen and in the Dynamic Island: cover, progress and buttons, even when the app is closed. Driven by this bridge (iOS 27, Mobile MA Unlimited).
- **Wake up to music** on your speakers, started by this bridge even while your iPhone is asleep (Mobile MA 5.3 or later, Unlimited).
- **Every room in one list.** Group speakers, save multi-room scenes and start music everywhere with one tap.
- **Away from home without a VPN.** Direct, encrypted WebRTC remote access, no port forwarding.
- **CarPlay with your whole library:** albums, playlists, podcasts, audiobooks and radio, with voice search.
- **Apple Watch and Apple TV:** skip, volume and favorites from your wrist, your library on the big screen.
- **A real Mac app** with sidebar, keyboard shortcuts, widgets and a player in the menu bar.
- **Endless mix:** start from any track, album, artist or playlist, and the queue keeps filling with similar music.
- **Sign in with Home Assistant** on iPhone and iPad.
- **Your library stays on your server.** No account, no third-party tracking. In 12 languages.

**Free on the App Store. Unlimited is a one-time purchase, no subscription, and one purchase covers iPhone, iPad, Mac and Apple TV.**

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-update&mt=8)

### What's new in the bridge

- **Alarms.** Mobile MA can keep its alarms on the bridge, and the bridge starts them on time, even when no iPhone or iPad is awake. At the alarm time it switches the player on, sets the start volume, plays the chosen playlist, album, radio station or favorite tracks as the user who set the alarm, and then raises the volume slowly if the alarm asks for it. It stops raising the volume as soon as someone changes it or pauses the player.
- Alarms need Mobile MA 5.3 or later with Unlimited and Music Assistant 2.10 or later, and the bridge's token must belong to an administrator or a service account, because only these may play on behalf of another user. The bridge checks this when it connects; the app shows why alarms are not available otherwise.
- A Music Assistant user only sees and changes their own alarms. The app proves who it is with its Music Assistant sign-in, which the bridge checks with your server; the bridge does not keep it.
- An alarm that was due while the bridge was off is caught up if it is at most 10 minutes late, otherwise it is marked as missed. If the bridge was running but could not reach Music Assistant, the alarm is marked as failed with the reason. No alarm goes off twice, also not after a restart.
- The status page in Home Assistant lists all alarms of the bridge: time, repeat, player, music, volume, the next time and how the last alarm went. It is read-only and only shown when you open the page from Home Assistant, not on port 8090.
- Before an alarm goes off, the bridge checks again that the user who set it still exists, is enabled and may use the player. Like Music Assistant itself, the bridge limits users to the players in their player filter, but not administrators: for them the filter only hides players in the lists.
- Registrations from the app can carry a device secret. The first device that sends one owns the bridge. Another device needs a valid Music Assistant sign-in of a user who may control players (not a guest) to take over, as before one device replaces the other.
- `/healthz` now only reports what the app needs to find the bridge: version, server, connection and the features of the bridge. It no longer lists sessions, players or Live Activities.
- Sync groups on Music Assistant 2.11: the Live Activity and the status page list the grouped speakers again, and the volume of a synced group is shown for the whole group.
- Everything except alarms works without an app update: Mobile MA keeps working with this bridge as before. Devices that do not send a device secret are accepted as before.

Unofficial. Mobile MA is an independent app and is not affiliated with Music Assistant or the Open Home Foundation.

## 0.4.2

![Mobile MA – independent, unofficial app for Music Assistant](https://raw.githubusercontent.com/apps4selfhosted/mobile-ma-bridge/main/images/mobile-ma-banner.png)

### Your Music Assistant, everywhere you are: Mobile MA

This bridge is the companion of **Mobile MA**, an independent app for Music Assistant on **iPhone, iPad, Mac, Apple Watch, Apple TV and CarPlay**. You already run the server side. This is what the app adds:

- **A card for every player** on the Lock Screen and in the Dynamic Island: cover, progress and buttons, even when the app is closed. Driven by this bridge (iOS 27, Mobile MA Unlimited).
- **Every room in one list.** Group speakers, save multi-room scenes and start music everywhere with one tap.
- **Away from home without a VPN.** Direct, encrypted WebRTC remote access, no port forwarding.
- **CarPlay with your whole library:** albums, playlists, podcasts, audiobooks and radio, with voice search.
- **Apple Watch and Apple TV:** skip, volume and favorites from your wrist, your library on the big screen.
- **A real Mac app** with sidebar, keyboard shortcuts, widgets and a player in the menu bar.
- **Endless mix:** start from any track, album, artist or playlist, and the queue keeps filling with similar music.
- **Sign in with Home Assistant** on iPhone and iPad.
- **Your library stays on your server.** No account, no third-party tracking. In 12 languages.

**Free on the App Store. Unlimited is a one-time purchase, no subscription, and one purchase covers iPhone, iPad, Mac and Apple TV.**

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-update&mt=8)

### What's new in the bridge

- A radio station that plays as a plain stream address instead of from your library now shows a cover on its Live Activity and in the Remote Session. Before, the card stayed without one, while the same station from the library had a cover on another player.
- For radio, the cover follows the song on air when the station sends a picture, as in the app. The station logo stays the fallback.
- Pictures Music Assistant reports for a player now load through the server's image proxy, like in the app.

Unofficial. Mobile MA is an independent app and is not affiliated with Music Assistant or the Open Home Foundation.

## 0.4.1

- The heart on the Live Activity and on the status page now shows whether the track is one of your favorites, and keeps showing it. Before, Music Assistant did not update the track after a change, so the bridge sent the old state again with the next update. The bridge now follows favorite changes, looks the state up once per track, and takes the change Mobile MA reports when you tap the heart on the card (Mobile MA 5.2 or later).
- Music Assistant 2.11 keeps favorites per user. The heart matches yours when the bridge uses a token of your own Music Assistant user.

## 0.4.0

- Every player that is playing now has its own Live Activity, up to three at once. Each shows the player's name and is updated on its own; a group stays one card. Needs Mobile MA 5.1 or later.
- When a fourth player starts, it takes the place of the card that has been paused longest. Cards of players that are playing stay.
- The status page no longer reloads as a whole. “Now playing” and the status update by themselves every few seconds.
- The status page lists every player that is playing, not only the one on the Lock Screen.
- “Now playing” has the same buttons as the card: favorite, previous, play/pause and next, or 15 seconds back and 30 seconds forward for audiobooks and podcasts. They appear only when you open the page through Home Assistant, because port 8090 has no sign-in.
- A player you pause stays on the page for 15 minutes, so you can resume it there.

## 0.3.1

- The Live Activity and the status page now show the artwork. Before, the bridge often read only the first part of the image and left the artwork out.

## 0.3.0

- The bridge now also drives Mobile MA's Live Activity, the card on the Lock Screen and in the Dynamic Island: it opens the card when a player starts, keeps title, artwork and progress current, and closes it 15 minutes after playback stops. Needs a Mobile MA version that registers for it (5.1 or later) and Live Activity switched on in Mobile MA › Settings › Playback.
- iOS asks on the Lock Screen for permission on the first two cards. Tap “Allow”, then “Always Allow”; the bridge can only update a card after that.
- iOS ends every Live Activity after eight hours. The bridge replaces the card shortly before that.
- The status page shows what is playing: artwork, title, artist and speakers.
- A card you swipe away stays away until playback has paused for 15 minutes.

## 0.2.1

- Switching off Remote Session in Mobile MA now signs the device off at the bridge: the bridge removes its push tokens from the relay and stops sending pushes until you switch it on again.

## 0.2.0

- New status page: **Open Web UI** (or **Mobile MA** in the sidebar, switch on Show in sidebar) shows whether the bridge reached Music Assistant, how many lock-screen sessions it serves and whether the app is paired.
- The page also links to [Mobile MA on the App Store](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-update&mt=8), with a QR code to scan with your iPhone.
- The documentation no longer mentions a volume slider on the lock screen; the session does not have one.

## 0.1.10

- Pushes now carry the time in the format iOS expects. Before, every push made the app's remote session extension crash, so the lock screen only caught up when iOS restarted it.
- A multi-channel speaker pair (Music Assistant 2.11) is now reported as a speaker, as the app does.

## 0.1.9

- Fewer pushes: one push per change instead of a burst when a track starts, none right after the app registers, no empty push after a restart.

## 0.1.8

- Pushes no longer contain empty (null) fields.

## 0.1.7

- Removing replaced push tokens from the relay now actually works (the relay rejected the request).

## 0.1.6

- A player on an external source (TV sound, Spotify Connect) no longer shows the last track played from Music Assistant.

## 0.1.5

- Push tokens of ended sessions are removed from the relay instead of piling up; a full channel is replaced automatically.

## 0.1.4

- No more repeated pushes while a track simply keeps playing; only seeking or a restart of the track sends a new position.

## 0.1.3

- The log no longer fills up with health check requests.

## 0.1.2

- The repository moved to github.com/apps4selfhosted/mobile-ma-bridge.
- Setup guide for Mobile MA 4.9: Settings › Remote Session finds the bridge by itself.

## 0.1.1

- The push relay is fixed and no longer a setting.
- Icon and logo.

## 0.1.0

- First packaged version: Home Assistant add-on and Docker image from the same source.
- The bridge creates and keeps its relay channel itself.
- Health endpoint no longer lists push tokens.
- Base image is pinned in the Dockerfile so the build works with current Supervisor versions.
