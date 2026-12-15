# Equilibrium

Open source network attached universal remote; aiming to become a drop-in replacement for Logitech's discontinued Harmony Hub.

**This software is in a very early stage of development and every update should be considered breaking!**

**Don't use this if you're looking for a stable piece of equipment that you can rely on!**

> [!WARNING]
> The Flutter app ([Equilibrium-Flutter](https://github.com/LeoKlaus/Equilibrium-Flutter)) and the native iOS app ([Equilibrium-iOS](https://github.com/LeoKlaus/Equilibrium-iOS)) are discontinued. Both are replaced by the new Kotlin Multiplatform app, [Equilibrium-KMP](https://github.com/LeoKlaus/Equilibrium-KMP), which covers iOS, Android, desktop and the web UI.

The setup currently requires at least some basic understanding of the Linux terminal, python and GPIO hardware.

If you run into any issues, check the [Troubleshooting](#troubleshooting) section. If you think you found a bug, please create an issue here on GitHub.

## Features

- [x] Record and send infrared commands
- [x] Emulate a bluetooth keyboard to control devices like the Apple TV (WIP)
- [x] Configurable scenes (activities) with user-definable start and stop macros
- [x] Track device state to make scene switches only execute necessary commands (WIP)
- [x] iOS, Android and desktop apps to control and manage the hub ([Equilibrium-KMP](https://github.com/LeoKlaus/Equilibrium-KMP))
- [x] Works with the original Harmony companion remote
- [x] Web frontend served by the hub (built from [Equilibrium-KMP](https://github.com/LeoKlaus/Equilibrium-KMP))

### Todo
- [ ] Expand support for physical remotes
- [ ] Home Assistant integration
- [ ] Philips Hue integration?
- [ ] Amazon Alexa integration?
- [ ] Improve set up guide
- [ ] Add some form of IR database

## Setup and usage

I've created a [Wiki in this repo](https://github.com/LeoKlaus/Equilibrium/wiki) to cover the basic setup and usage of Equilibrium.

### Docker

Equilibrium can also be run in Docker.
`scripts/setup_host.sh` sets up the host (Docker, SPI, IR overlays) and
creates a ready-to-use `~/Equilibrium/` directory for you:

```bash
curl -fsSL https://raw.githubusercontent.com/LeoKlaus/Equilibrium/main/scripts/setup_host.sh | bash
```

Or, if you already have `docker-compose.yml` (e.g. from a clone):

```bash
docker compose up -d
```

The container runs privileged with host networking to reach the RF24
radio (SPI/GPIO), the IR blaster/receiver (`/dev/lircX`), Bluetooth
(D-Bus) and mDNS. Your database, uploaded images and other settings are
stored in `./config` on the host and persist across container
recreation.

Log verbosity is set via the `LOG_LEVEL` environment variable in
`docker-compose.yml` (`DEBUG`, `INFO`, `WARNING`, `ERROR` or
`CRITICAL`).

The name Equilibrium advertises over mDNS/Bonjour is set via the
`INSTANCE_NAME` environment variable (defaults to `Equilibrium`).
If you run more than one hub on the same network, each one has to have its own name.

Some hosts (notably Apple TVs) only show their pairing prompt once the hub
initiates pairing. By default, the hub does that by itself when a new,
unpaired device connects within about a minute of starting the advertisement
(`POST /bluetooth/start_advertisement`). Set `BLUETOOTH_AUTO_PAIR=false`
(e.g. in `.env`) to turn that off; pairing can then still be manually started with
`POST /bluetooth/start_pairing`.

Browsers only let a web app call the API if the hub allows it. By default, that's
every web app served from the hub's own host (`localhost`, its hostname and its IPv4
addresses at startup). To allow other hosts, list them in `CORS_ALLOWED_HOSTS`
(comma separated, hostnames without ports, e.g. `CORS_ALLOWED_HOSTS=my-laptop.local,192.168.1.50`
in `.env`).

## Pictures

### The Hub
![Image of the hub itself](Extras/Images/hub-small.png)

### The App
![UI Screenshots](Extras/Images/UI-Screenshots.png)

## Troubleshooting

If an error occurs, you should check the output from Equilibrium. If you have daemonized it, you can do so via `journalctl`.
In some cases, you may want to use the `--verbose` or `--debug` flags to get more verbose logs, though I don't recommend using either for longer times due to the number of log entries they create.

### Bluetooth: "Failed to register advertisement"

If `POST /bluetooth/start_advertisement` fails with `Failed to register advertisement` and the hub is not discoverable, check the kernel version (`uname -r`).

Raspberry Pi OS kernels **6.18.34 up to (not including) 6.18.36** reject the advertising data that BlueZ 5.82 sends, so no BLE advertisement can be registered, regardless of what Equilibrium does. `btmon` shows `Add Extended Advertising Data` failing with `Invalid Parameters (0x0d)`.

Update the kernel and reboot:

```bash
sudo apt update && sudo apt full-upgrade
sudo reboot
```

Kernel 6.18.36 or newer fixes it ([raspberrypi/linux#7473](https://github.com/raspberrypi/linux/issues/7473)).
