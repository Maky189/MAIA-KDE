# MAIA-KDE

KDE Plasma on Wayland as a second desktop next to the Hyprland of [MAIA](https://github.com/Maky189/MAIA), on the same account. Both desktops share your apps, settings and files. Only the parts that would let one desktop change the other are kept apart.

It is made for a machine that already runs MAIA: Arch Linux or an Arch based distro, Hyprland started by UWSM, the Noctalia shell and Noctalia Greeter.

## Install

Run the following as your normal user.

```bash
git clone https://github.com/Maky189/MAIA-KDE.git
cd MAIA-KDE
./install.sh
```

This runs one interactive `sudo pacman -Syu --needed` transaction with [the Plasma packages](packages.txt). It includes the full system upgrade. Review the download and disk space totals before accepting, especially if Btrfs snapshots are enabled. The installer keeps greetd and Noctalia Greeter, and leaves snapshots, hardware setup and MAIA's own files alone apart from the changes listed below.

If Plasma is already installed, `./install.sh --configure-only` applies just the session configuration without sudo. Reboot after changing service startup links. `./install.sh --yes` lets pacman continue without asking.

After the upgrade completes, **reboot**. In Noctalia Greeter choose **Plasma** or **Hyprland (uwsm-managed)** and sign in with your usual account. To switch, save your work and **log out** to the greeter. In Hyprland use `Super + Alt + C` → Logout. In Plasma use the application menu → Log Out. Locking the screen leaves the session running. Run one graphical session at a time because the account shares a user service manager and D-Bus.

### What is shared and what stays separate

Both desktops use the same `~/.config`, so every app keeps one set of settings and data: Brave, VS Code, Discord, JetBrains, Steam, Fish, Kitty, Neovim and anything you install later. Your home, projects and game libraries are shared too. Only the parts that would let one desktop change the other are kept apart.

| | Hyprland | Plasma |
| --- | --- | --- |
| Wallpaper | Noctalia | Plasma's own wallpaper and lock screen picture, set in Plasma |
| Colors | Noctalia wallpaper colors | The same colors, from the shared `kdeglobals` and `noctalia.colors` |
| Kitty | See-through with blur | Solid, from `~/.config/kitty/desktop-KDE.conf`, because Wobbly Windows drops blur while a window moves |
| Startup | MAIA chat, Brave preload and launcher grid (`NotShowIn=KDE`), and Discord | Discord, minimized, plus Plasma's own startup apps |
| Default apps | `mimeapps.list` | `kde-mimeapps.list` first: Dolphin for folders, Kate for text and Brave for web links, then `mimeapps.list` |
| Keyring | GNOME Keyring | GNOME Keyring too. KWallet is turned off |
| GTK theme | Noctalia's GTK files and gsettings | Read only. Plasma's GTK sync module is turned off |
| Window buttons in GTK apps and Brave | Close only, GNOME's default | Minimize, maximize and close, from a read-only dconf layer (`~/.config/maia-kde/`) that only Plasma reads, under the shared database. Hyprland's UWSM env drops it |
| Screen sharing and file dialogs | Hyprland and GTK portals | KDE portal |
| Laptop helpers | Existing enabled `battery-guard` and `pad-desktop` follow the Hyprland session | PowerDevil handles power management |

The [Plasma startup script](files/00-maia.sh) runs before [Plasma configures the desktop](https://github.com/KDE/plasma-workspace/blob/v6.8.4/startkde/startplasma.cpp). It only selects Plasma's Qt theme, because Hyprland's UWSM environment selects qt6ct. Each desktop uses its packaged [portal selection](https://flatpak.github.io/xdg-desktop-portal/docs/portals.conf.html). Keep these settings out of `/etc/environment` and shell profiles.

Brave, like other Chromium browsers, encrypts cookies with a key from the keyring, and under Plasma it looks in KWallet by default. A different keyring means it cannot read the cookies saved in Hyprland, so it deletes them and you are signed out of every website. The setup adds `--password-store=gnome-libsecret` to `~/.config/brave-flags.conf` and sets `Enabled=false` in `kwalletrc`. Only the `brave` wrapper script reads that file, and Brave's web apps and desktop shortcuts start `/opt/brave-bin/brave` directly. Opening one of them first in Plasma would sign you out again, so the setup points them at the wrapper. It also sets `CHROME_WRAPPER=/usr/bin/brave` in `~/.config/environment.d/`, as Brave's official packages do, so web apps installed later point there too. That variable takes effect at the next login. Cookies Brave has already deleted cannot be brought back, because Brave overwrites deleted data. The same happens whenever Brave starts while the keyring is still locked, so MAIA makes signing in unlock GNOME Keyring, and this installer warns if it does not. KWallet would otherwise take over the Secret Service in Plasma, hiding the logins that apps such as JetBrains IDEs and `gh` keep in GNOME Keyring. VS Code already uses `"password-store": "basic"` in `~/.vscode/argv.json`, which works the same in both.

An earlier version copied Noctalia's wallpaper into Plasma at every login, replacing the wallpaper picked in Plasma. Running the setup now backs up and removes that helper. Plasma's file search (Baloo) indexes file names only and skips `~/Games`, so game installs and updates don't trigger indexing.

Some settings belong to both desktops by design. KDE apps read their colors from the shared `kdeglobals`, so Plasma follows the Noctalia colors of the Hyprland wallpaper. Noctalia merges only its color groups into that file and keeps Plasma's other settings. A color scheme picked in Plasma's System Settings also changes KDE apps such as Dolphin in Hyprland, until Noctalia next applies its colors. A default app changed in Plasma's settings goes to the shared `mimeapps.list`. The power profile is system-wide, so a profile picked in either desktop stays in the other. Re-running the setup preserves your Plasma preferences, except that it turns KWallet off again.

Plasma registers session markers such as `KDE_FULL_SESSION` and its `kdedefaults` folder with the user service manager, which stays up for about ten seconds after logout. MAIA's `~/.config/uwsm/env` drops them, so a quick switch does not make Hyprland apps behave as if they ran in Plasma. UWSM clears Hyprland's own variables when that session stops.

### Check the switch or go back

Run `printenv XDG_CURRENT_DESKTOP XDG_CONFIG_HOME` in each desktop. Expect `KDE` in Plasma and `Hyprland` in Hyprland, with `XDG_CONFIG_HOME` unset or `~/.config` in both. Open Brave in each and check that you stay signed in. Try a file dialog and screen sharing too. Plasma keeps its own display settings, separate from Hyprland's monitor rules, so set the resolution of an external screen in Plasma's Display Configuration too.

If Plasma fails to start, select **Hyprland (uwsm-managed)** at the greeter. You can keep using it with KDE installed. The setup backs up changed files and original service links under `~/.maia-backup/<timestamp>/`.

The first version of this setup gave Plasma its own `~/.config/maia-plasma`, so apps started there with fresh settings. Running the setup again copies Plasma's panels, display layout and shortcuts from it into `~/.config`, without replacing any file that is already there. It then moves the old folder and its dconf database to the backup. When run from inside such a Plasma session, it leaves the folder in place until the next run.

## What is in this repo

- `install.sh`: the upgrade, then `configure.py`
- `configure.py`: the session setup. It backs up every file it changes to `~/.maia-backup/<timestamp>/` and is safe to run again.
- `files/`: the Plasma startup script, Plasma defaults for new installs, Kitty's Plasma override and the rule that keeps MAIA's laptop helpers in Hyprland
- `packages.txt`: the Plasma packages
- `tests/test_kde.py`: run `python3 tests/test_kde.py` to test the setup in a temporary home, with a private D-Bus session and package operations stubbed out

## License

[MIT](LICENSE)
