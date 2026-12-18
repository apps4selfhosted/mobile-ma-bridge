# Changelog

## 0.4.2

- A radio station that plays as a plain stream address instead of from your library now shows a cover on its Live Activity and in the Remote Session. Before, the card stayed without one, while the same station from the library had a cover on another player.
- For radio, the cover follows the song on air when the station sends a picture, as in the app. The station logo stays the fallback.
- Pictures Music Assistant reports for a player now load through the server's image proxy, like in the app.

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
