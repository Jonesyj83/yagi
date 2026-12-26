# Yagi

Free-to-air and free streaming TV in one place on Android TV. Open it and the channels are
already there: 7, 9, 10, SBS, ABC, their streaming channels and Plex's free channels, in one
list with one guide. No accounts, no logins, no ads, no subscriptions.

The app is a plain player. The channel lists live in this repo, rebuilt every day from public
sources, and the app pulls them in the background. You can still add your own playlists or
portals on top if you have one.

**[Download the latest APK](https://github.com/Jonesyj83/yagi/releases/latest)**


## What's in it

- Free-to-air channels for your city (picked in Settings), with the normal channel numbers
  (7, 72, 74, 9, 10, 30 ...)
- 7plus, 9Now, 10 Play, SBS and ABC streaming channels, grouped by network
- Plex free channels, grouped by category
- One guide across all of them, plus favourites, search, recording, pause and rewind of live
  TV, multi-view, parental lock and a sleep timer
- Channel lists and guide refresh themselves every 12 hours

## Install

Grab the APK from [Releases](https://github.com/Jonesyj83/yagi/releases/latest) and sideload
it, or use the Downloader app on the TV. Android 6.0 or newer, built for Android TV and Google
TV.

Nothing to configure. The first open takes a few seconds while the lists download.

## How the lists work

`mirror/build_mirror.py` runs once a day (`mirror/publish.sh`, from a machine in Perth so
the stream checks see an Australian connection) and publishes to the `mirror` branch:

- `au-<city>.m3u8` + `au-<city>.xml.gz` - one free-to-air list per capital city (Adelaide,
  Brisbane, Canberra, Darwin, Hobart, Melbourne, Perth, Sydney), with the 7/9/10/SBS/ABC
  streaming channels grouped by network and numbered
- `plex.m3u` + `plex.xml.gz` - Plex's free channels
- `pluto-us`, `xumo-us`, `tubi-us`, `rakuten-uk`, `pluto-uk` - optional streaming packs,
  grouped by genre (News, Sports, Movies, Comedy, Drama & Action, Crime & Mystery,
  Sci-Fi & Horror, Reality, Documentaries, Food & Home, Travel & Lifestyle, Kids & Family,
  Music, Classic TV, Gaming, Other Languages)

Every stream is opened before it is published: dead ones are dropped, and anything
rate-limited is retried instead of being written off. Channels already covered by an earlier
list are dropped by name, so the same channel never appears twice.

Built from public community lists: [i.mjh.nz](https://i.mjh.nz) (Australian channels and
guide) and [s-digweed](https://github.com/s-digweed)'s PlexTV, AltPluto, Xumo, Tubi and
RakutenTV projects. The streams belong to the broadcasters and those services; this repo only
points at them.

In the app, Settings -> Channels picks the city and switches the packs on and off.
`stats.json` on the `mirror` branch shows what the last build kept and what it dropped. The
workflow in `.github/workflows/mirror.yml` can run the build by hand from GitHub too.

## Features


**Live TV**
- Channel list with groups down the side, a preview window and now/next information
- Preview first, OK again for full screen; channel up/down zapping and numeric entry
- HLS, DASH and MPEG-TS through Media3/ExoPlayer
- Audio track and subtitle pickers, audio passthrough, pause and rewind with a scrubbable bar

**Guide**
- XMLTV import, plain or gzipped, with a grid, time ruler, current-time marker and programme
  details
- Guide offset setting when a provider's times are wrong

**Recording and reminders**
- Record what you're watching or schedule from the guide, with start and end padding
- Reminders that pop up before a programme starts

**Multi-view**
- Two, three or four live channels on one screen; sound follows the focused screen

**Comfort**
- Sleep timer, open the last channel on start, picture-in-picture, background playback
- Favourites, recently watched, search across channels and programmes
- Hide, reorder and rename groups, clean up channel names
- PIN lock with channels and whole groups blocked
- 32 languages
- Send any stream to another player (VLC, MX Player) if ExoPlayer struggles with it

## Remote control

| Key | Channel list | Player |
|---|---|---|
| OK | preview the channel, OK again for full screen | show controls / retry |
| Long-press OK | channel options | options: tracks, record, sleep, multiview, external player |
| Up / Down, CH+ / CH- | move | previous / next channel |
| Back | back to groups, clear search, then exit | back to the list |

In multiview the D-pad moves between screens, OK opens the focused screen's options, and
CH+ / CH- change its channel.

## Supported devices

- Android 6.0 (API 23) and newer
- Shield TV, Chromecast with Google TV, Sony, TCL, Hisense, Philips, Xiaomi Mi Box and the
  Amlogic boxes; no Google Play Services dependency
- Phones and tablets are not supported yet: the app is TV (leanback) only

## Known limits

- Recording captures the stream as it arrives
- Guide depth depends on the source: the Perth guide runs about two days ahead, Plex's
  further
- Event channels come and go; the next refresh picks up changes, usually within 12 hours

## Building

Requires JDK 17+ and the Android SDK with compileSdk 36.

```
./gradlew assembleDebug     # app/build/outputs/apk/debug/app-debug.apk
./gradlew test              # parser and logic tests, run on the JVM
./gradlew assembleRelease   # signed if local.properties has the keystore entries
```

Release builds read the signing key from `local.properties`, which is not committed:

```
yagi.storeFile=/path/to/keystore.jks
yagi.storePassword=...
yagi.keyAlias=...
yagi.keyPassword=...
```

## How it's put together

```
mirror/build_mirror.py   builds the lists published to the mirror branch
app/src/main/java/com/yagi/tv/
  data/db/               Room entities and DAOs
  data/parser/           M3U, XMLTV, Xtream Codes and Stalker clients, unit-tested on the JVM
  data/repository/       import and refresh logic
  player/                Media3 setup, playback service, timeshift buffer
  ui/                    channel list, guide, player, VOD, playlists, recordings, settings
```

## Licence

Apache 2.0, see [LICENSE](LICENSE).

Not affiliated with any broadcaster, playlist provider, or TV manufacturer.

If it's useful to you, [buy me a beer](https://buymeacoffee.com/jonesy).
