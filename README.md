<img src="assets/icon.svg" width="64" height="64" alt="">

# MAGDA Flatpak

An unofficial x86_64 Linux package of [MAGDA](https://github.com/Conceptual-Machines/magda-core), an open source digital audio workstation. It is built from the source of each upstream release, currently a beta. Report packaging problems [here](https://github.com/0cwa/magda-flatpak/issues) and application problems [upstream](https://github.com/Conceptual-Machines/magda-core/issues).

## Install

Download `magda-x86_64.flatpak` from [Releases](https://github.com/0cwa/magda-flatpak/releases), then

```sh
flatpak remote-add --user --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install --user ./magda-x86_64.flatpak
flatpak run io.github._0cwa.MAGDA
```

## Set up sound

Open the Audio & MIDI settings. On PipeWire systems, which is most current distributions, choose **JACK**. Otherwise choose **ALSA**. Nothing else needs installing on your system.

If MAGDA says it could not get real-time priority, see [Real-time priority](docs/permissions.md#real-time-priority). xdg-desktop-portal 1.21.0 to 1.22.1 has a bug that causes this in every Flatpak.

## Plugins

MAGDA loads VST3 and LV2 plugins from `~/.vst3` and `~/.lv2`, and from Flatpak extensions:

```sh
flatpak search org.freedesktop.LinuxAudio.Plugins
flatpak install flathub org.freedesktop.LinuxAudio.Plugins.LSP//26.08
```

Choose the `26.08` branch. Plugins from your distribution's packages are not visible to the sandbox.

## Settings and permissions

Settings, plugin lists, models and API keys are in `~/.var/app/io.github._0cwa.MAGDA/config/MAGDA/`, separate from the AppImage's `~/.config/MAGDA/`. With MAGDA closed, you can copy that folder over to keep your setup. Presets and renders stay in `MAGDA` in your Documents folder, which both share.

The app can read and write your home folder and mounted drives. [Permissions](docs/permissions.md) explains why, what was left out, and how to narrow it.

To control MAGDA from an MCP client, copy the configuration from its Connections settings. It starts the bridge with `flatpak run --command=magda-mcp io.github._0cwa.MAGDA`. MCP servers that MAGDA starts itself run inside the sandbox, which has no Node.js, so those started with `npx` do not work.

## Build

With [Flatpak Builder](https://flathub.org/apps/org.flatpak.Builder) and Flathub configured:

```sh
just check
just build-bundle
```

The first build compiles about 2,600 files and needs roughly 10 GB of disk.

## Maintenance

`scripts/update-magda.py [TAG]` pins a release: its commit, submodules, and every archive its CMake build would download. A daily workflow does this for new releases, betas included, and commits only after the result builds and starts.

`patches/` holds the changes MAGDA needs in a sandbox:

| Patch | Change |
|---|---|
| `realtime-portal` | Asks the desktop portal for real-time priority, since rtkit cannot identify sandboxed threads |
| `xdg-config-home` | Follows `XDG_CONFIG_HOME`, so settings stay in the app's own folder |
| `flatpak-integration` | Gives MCP clients a command that works from outside, and leaves update prompts to Flatpak |

Pushes to main build once and create a GitHub release for each new version. To also publish a signed repository, select GitHub Actions as the Pages source, set the secrets `FLATPAK_GPG_PRIVATE_KEY` and `FLATPAK_GPG_KEY_ID`, and set the variable `PUBLISH_FLATPAK_REPO=true`.

MAGDA is licensed under GPL-3.0-or-later.
