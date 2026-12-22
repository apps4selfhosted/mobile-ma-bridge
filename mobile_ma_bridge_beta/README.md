# Mobile MA Bridge (Beta)

Unofficial. This is the beta of Mobile MA Bridge: a pre-release that gets new
features first and may contain bugs. For everyday use, run the stable
**Mobile MA Bridge** from the same repository.

It works with Mobile MA as before, including the version on the App Store
today. Alarms come with Mobile MA 5.3. Only one of the two bridges may run,
both use port 8090. Keep the stable bridge installed and only stop it, so its
settings stay.

**Switching to the beta**

1. Install the beta and enter the Music Assistant URL and token on its
   Configuration tab. For alarms the token must belong to an administrator or
   a service account.
2. Stop **Mobile MA Bridge** and switch off its Start on boot.
3. Start the beta, then tap **Search for Bridge** in Mobile MA › Settings ›
   Remote Session.

**Switching back**

1. Stop the beta and switch off its Start on boot.
2. Start **Mobile MA Bridge** again and switch its Start on boot back on.
3. Tap **Search for Bridge** in Mobile MA once more.

Alarms set with the beta do not go off under the stable bridge. They stay in
the beta and go off again when you switch back to it.

Details, including the sidebar and the other settings, are on the
Documentation tab.

---

## About Mobile MA Bridge

Unofficial. Mobile MA is an independent app and is not affiliated with Music
Assistant or the Open Home Foundation.

![Mobile MA – independent, unofficial app for Music Assistant](https://raw.githubusercontent.com/apps4selfhosted/mobile-ma-bridge/main/images/mobile-ma-banner.png)

## Mobile MA: your music, your server, everywhere

Mobile MA is an independent app for Music Assistant on **iPhone, iPad, Mac and
Apple TV**, with Apple Watch, CarPlay, Siri and widgets. Control every player
and multiroom group, browse your library and stream straight to your iPhone,
at home or on the go. It talks directly to your own
server, no account needed.

[![Download on the App Store](https://www.mobile-ma.app/img/appstore-badge-en.svg)](https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct=HA-Bridge-store&mt=8)

Free on the App Store. Unlimited is a one-time purchase, no subscription.
More at [mobile-ma.app](https://www.mobile-ma.app/en/).

## What this app does

It keeps the lock-screen session of Mobile MA (iOS 27) current while the
iPhone app is asleep, by forwarding player changes from your Music Assistant
server through our push relay to Apple's push service. With Mobile MA 5.1 it also
opens and updates a Live Activity per playing player on the Lock Screen and in the Dynamic
Island, and it starts the alarms you set in Mobile MA on time, even when no iPhone is awake. **Open Web UI** shows what is playing, the bridge status and a
QR code for the App Store; switch on **Show in sidebar** to keep it in the
Home Assistant sidebar as **Mobile MA**.

Needs Mobile MA 4.9 or later on iOS 27 with Mobile MA Unlimited. See the
Documentation tab for setup.
