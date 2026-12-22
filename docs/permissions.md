# What the sandbox allows, and why

A DAW needs hardware, low latency, your sample library and other people's plugins. This page covers each permission in `io.github._0cwa.MAGDA.yml`, what was left out, and where distributions differ.

## Granted

| Permission | What needs it |
|---|---|
| `--socket=x11`, `--share=ipc` | JUCE, the toolkit MAGDA uses, draws through X11, and Linux plugin editors embed as X11 windows. Wayland sessions run it through XWayland. |
| `--device=dri` | Graphics, and running local AI models on the GPU through Vulkan. |
| `--socket=pulseaudio` | Sound on every distribution, through PulseAudio or PipeWire. Flatpak also exposes `/dev/snd` with it, so ALSA audio interfaces and MIDI controllers work without `--device=all`. |
| `--filesystem=xdg-run/pipewire-0` | The JACK driver, which is the low-latency choice on PipeWire systems. |
| `--share=network` | Model downloads, AI providers, Ableton Link, OSC and the local remote-control API. MAGDA works offline without it. |
| `--filesystem=home` | Projects refer to samples by absolute path. Plugins in `~/.vst3` and `~/.lv2` read presets and content from wherever their installer put them. |
| `--filesystem=xdg-documents`, `xdg-music` | The same folders when you have moved them outside your home. MAGDA keeps presets and renders in Documents. |
| `--filesystem=/media`, `/run/media`, `/mnt` | Sample libraries on other drives. Distributions mount them in different places. |
| `--env=TMPDIR=/var/tmp` | Recordings in an unsaved project. The sandbox's `/tmp` is held in memory and lost on exit, along with anything MAGDA could have recovered. |
| `--env=VST3_PATH`, `LV2_PATH` | Plugins installed as Flatpak extensions. |

Writing to your home folder is a broad permission: treat this as a compatibility sandbox, not as protection from a malicious plugin. To narrow it, allow only the folders you use:

```sh
flatpak override --user io.github._0cwa.MAGDA --nofilesystem=home \
  --filesystem=~/.vst3 --filesystem=~/.lv2 --filesystem=xdg-documents --filesystem=xdg-music
```

Plugins that keep content elsewhere will then lose it until you add those folders too.

## Left out

| Permission | Why |
|---|---|
| `--device=all` | Other DAWs on Flathub use it. It adds webcams, input devices and disks, and nothing here needs those. |
| `--system-talk-name=org.freedesktop.RealtimeKit1` | Often suggested, but it does not work. rtkit identifies a thread by its process ID, and the sandbox has its own numbering. See below. |
| `--talk-name=org.freedesktop.Flatpak` | Would let MAGDA and every plugin run any command on your system. |
| `--device=shm` | Only for the original JACK server. See below. |
| `--filesystem=host` | Adds system folders such as `/opt` and `/srv`. Grant the one you need if your samples are there. |
| `--socket=wayland` | JUCE cannot use it. |

Open and save dialogs are your desktop's own. A file you pick inside the granted folders keeps its real path. One you pick elsewhere opens through a temporary path that covers only that file, so a project saved there cannot find its samples again: grant the folder first.

## Real-time priority

Audio threads need real-time priority to avoid crackling at small buffer sizes. MAGDA asks for it in this order:

1. Directly, if your account has a real-time limit. This gives priority 80 and works on every distribution.
2. Through the desktop portal, which passes the request to rtkit with the right process IDs. This gives priority up to 20. MAGDA itself only knows how to ask rtkit directly; `patches/realtime-portal.patch` adds the portal.

**xdg-desktop-portal 1.21.0 to 1.22.1 refuses this for every Flatpak** ([bug](https://github.com/flatpak/xdg-desktop-portal/issues/2169)). Version 1.22.2 fixes it. The portal has offered real-time priority since 1.12, but Ubuntu 22.04's version refuses it too, so it and older distributions need the first route.

MAGDA's Audio & MIDI settings show a notice when neither worked. The setup button there cannot change your system from inside the sandbox. Set the limit up yourself, then log out and in:

```sh
sudo groupadd --system --force audio
printf '@audio - rtprio 95\n@audio - memlock unlimited\n' | sudo tee /etc/security/limits.d/95-magda-audio.conf
sudo usermod -aG audio "$USER"
```

On Fedora Atomic desktops and others with groups in `/usr/lib/group`, first run `grep '^audio:' /usr/lib/group | sudo tee -a /etc/group` if `/etc/group` has no `audio` line.

## Where distributions differ

- **PipeWire** (Fedora, Ubuntu 22.10 and later, Debian 12 GNOME and later, most others): choose the JACK driver. Nothing needs installing; the Flatpak has PipeWire's own JACK library.
- **PulseAudio** (Linux Mint 21, Debian 11, some minimal setups): choose ALSA. The JACK driver finds no devices.
- **Original JACK server** (jackd): not supported. The bundled library speaks PipeWire only.
- **Distribution plugin packages** in `/usr/lib/vst3` and `/usr/lib/lv2` are not visible. They are built against your distribution's libraries, which the sandbox does not have. Install the Flatpak extension instead, or put the developer's own download in `~/.vst3` or `~/.lv2`.
