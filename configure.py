"""Set up KDE Plasma next to MAIA's Hyprland on the same login. Run via install.sh.

Both desktops use the same ~/.config, so every app keeps one set of settings and
data. Only the few things that would let one desktop change the other are kept
apart: autostart entries, laptop services, the keyring and GTK theme writes.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
FILES = HERE / "files"
HOME = Path.home()
CONFIG = HOME / ".config"
# The first version gave Plasma its own XDG_CONFIG_HOME here. Apps started there
# with fresh settings, so its Plasma files move back into ~/.config.
OLD_PLASMA = CONFIG / "maia-plasma"
# Old Plasma files that must not replace or shadow the shared ones.
OLD_ONLY = {"kdeglobals", "mimeapps.list", "dconf-profile", "kdedefaults", "kconf_updaterc"}

def backup(path, root):
    saved = root / path.relative_to(HOME)
    if os.path.lexists(saved):
        return  # The first copy of this run is the original.
    saved.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, saved, follow_symlinks=False)


def put(path, text, backups, *, seed=False):
    """Keep user-edited defaults on every subsequent run, even if symlinked."""
    if os.path.lexists(path):
        if seed or path.read_text() == text:
            return
        backup(path, backups)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        tmp.write(text)
    os.replace(tmp.name, path)


def kde_key(path, groups, key, value, backups, *, seed=False):
    """Set one KDE setting with KDE's own tools. seed=True keeps an existing value."""
    where = ["--file", str(path)]
    for group in groups:
        where += ["--group", group]
    where += ["--key", key]
    current = subprocess.run(["kreadconfig6", *where], capture_output=True, text=True,
                             check=True).stdout.rstrip("\n")
    if current == value or (seed and current):
        return
    if path.exists():
        backup(path, backups)
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["kwriteconfig6", *where, value], check=True)


def retire_old_plasma(backups):
    if not OLD_PLASMA.is_dir() or OLD_PLASMA.is_symlink():
        return
    # Panels, display layout, shortcuts and other Plasma-only files come along.
    for entry in sorted(OLD_PLASMA.iterdir()):
        target = CONFIG / entry.name
        if entry.is_symlink() or entry.name in OLD_ONLY or os.path.lexists(target):
            continue
        if entry.is_dir():
            shutil.copytree(entry, target, symlinks=True)
        else:
            shutil.copy2(entry, target)
    # A running Plasma from the first version keeps writing here until it logs
    # out, so the folder moves to the backup on the next run from a new login.
    if Path(os.environ.get("XDG_CONFIG_HOME", CONFIG)) == OLD_PLASMA:
        print(f"  Leaving {OLD_PLASMA} until this Plasma session logs out.")
        return
    for old in (OLD_PLASMA, CONFIG / "dconf/maia_plasma"):
        saved = backups / old.relative_to(HOME)
        if os.path.lexists(old) and not os.path.lexists(saved):
            saved.parent.mkdir(parents=True, exist_ok=True)
            os.rename(old, saved)  # Same filesystem: one rename, links untouched.


def plasma_defaults(backups):
    for source in (FILES / "defaults").iterdir():
        put(CONFIG / source.name, source.read_text(), backups, seed=True)
    # Desktop-specific associations (XDG mime apps spec) only apply in Plasma.
    defaults = {"inode/directory": "org.kde.dolphin.desktop;", "text/plain": "org.kde.kate.desktop;"}
    if shutil.which("brave"):
        for key in ("text/html", "x-scheme-handler/http", "x-scheme-handler/https"):
            defaults[key] = "brave-browser.desktop;"
    lines = "".join(f"{key}={value}\n" for key, value in defaults.items())
    put(CONFIG / "kde-mimeapps.list", "[Default Applications]\n" + lines, backups, seed=True)
    # Same cursor as Hyprland, read from its UWSM environment.
    env = CONFIG / "uwsm/env"
    found = dict(re.findall(r'^export (XCURSOR_THEME|XCURSOR_SIZE)="?([^"\n]+)"?$',
                            env.read_text() if env.is_file() else "", re.MULTILINE))
    for name, key in (("XCURSOR_THEME", "cursorTheme"), ("XCURSOR_SIZE", "cursorSize")):
        if name in found:
            kde_key(CONFIG / "kcminputrc", ["Mouse"], key, found[name], backups, seed=True)


def protect_hyprland(backups):
    # kde-gtk-config (if ever installed) would rewrite Hyprland's GTK theme and gsettings.
    kde_key(CONFIG / "kded5rc", ["Module-gtkconfig"], "autoload", "false", backups)
    # One keyring for both desktops. KWallet would otherwise take over the Secret
    # Service in Plasma, so apps could not find logins saved in GNOME Keyring.
    kde_key(CONFIG / "kwalletrc", ["Wallet"], "Enabled", "false", backups)
    # Chromium browsers pick KWallet in Plasma unless told otherwise, then drop
    # every cookie they cannot decrypt, signing you out of all websites.
    flags = CONFIG / "brave-flags.conf"
    text = flags.read_text() if flags.is_file() else ""
    if not re.search(r"^\s*--password-store\b", text, re.MULTILINE):
        text += "" if not text or text.endswith("\n") else "\n"
        text += "# Same keyring in Hyprland and Plasma, so logins survive switching.\n"
        put(flags, text + "--password-store=gnome-libsecret\n", backups)


def brave_web_apps(backups, wrapper=Path("/usr/bin/brave")):
    # That flag is read by the brave wrapper script. Installed web apps start the
    # binary directly unless CHROME_WRAPPER names the wrapper, as Brave's own
    # packages set it, so a web app opened first in Plasma would skip the flag.
    if not wrapper.is_file():
        return
    put(CONFIG / "environment.d/brave-wrapper.conf",
        f"# Brave writes this into the web apps it installs, so they get brave-flags.conf.\n"
        f"CHROME_WRAPPER={wrapper}\n", backups)
    # Brave also copies its shortcuts to the desktop folder, which was the home
    # folder before ~/Desktop existed. Links point at the menu entries above.
    desktop = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True).stdout.strip()
    folders = {HOME / ".local/share/applications", HOME / "Desktop", HOME, Path(desktop or HOME)}
    for entry in sorted(e for folder in folders for e in folder.glob("brave-*.desktop")):
        if entry.is_symlink() or not entry.is_file():
            continue
        text = entry.read_text()
        fixed = re.sub(r"^Exec=/opt/brave-bin/brave(?=\s|$)", f"Exec={wrapper}", text, flags=re.MULTILINE)
        if fixed != text:
            mode = entry.stat().st_mode & 0o777  # Plasma trusts desktop icons by their run bit.
            put(entry, fixed, backups)
            entry.chmod(mode)


def window_buttons(backups):
    # Stock Plasma copies KWin's buttons into GNOME's button-layout through its GTK
    # sync module, which stays off because it would rewrite Hyprland's GTK theme.
    # A read-only dconf layer that only Plasma reads restores minimize and maximize.
    if not shutil.which("dconf"):
        return
    folder = CONFIG / "maia-kde"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(FILES / "dconf/plasma-defaults", tmp)
        built = Path(tmp) / "plasma.db"
        subprocess.run(["dconf", "compile", str(built), tmp], check=True)
        db = folder / "plasma.db"
        if not db.is_file() or db.read_bytes() != built.read_bytes():
            shutil.copy(built, db)
    # The shared user database comes first: it is where changes go, and it wins.
    put(folder / "dconf-profile", f"user-db:user\nfile-db:{folder / 'plasma.db'}\n", backups)


def retire_wallpaper_helper(backups):
    # Each desktop keeps its own wallpaper and lock screen picture. An earlier
    # version copied Noctalia's into Plasma at every login, replacing Plasma's own.
    for old in (HOME / ".local/bin/maia-plasma-wallpaper",
                CONFIG / "autostart/maia-plasma-wallpaper.desktop"):
        if os.path.lexists(old):
            backup(old, backups)
            old.unlink()


def solid_kitty(backups):
    # Wobbly Windows switches blur off while a window moves, so a see-through
    # Kitty would show the desktop behind it. Hyprland keeps its glass Kitty.
    put(CONFIG / "kitty/desktop-KDE.conf", (FILES / "kitty/desktop-KDE.conf").read_text(), backups)
    conf = CONFIG / "kitty/kitty.conf"
    text = conf.read_text() if conf.is_file() else ""
    if conf.is_file() and "desktop-${XDG_CURRENT_DESKTOP}.conf" not in text:
        text += "" if text.endswith("\n") else "\n"
        put(conf, text + "\n# Per-desktop overrides: desktop-KDE.conf in Plasma."
            " Nothing loads when the file is missing.\nglobinclude desktop-${XDG_CURRENT_DESKTOP}.conf\n", backups)


def scope_services(backups):
    # These two laptop-specific helpers aren't part of a fresh MAIA install.
    # Move only existing enablement links. Never enable a disabled service.
    units = CONFIG / "systemd/user"
    for unit in ("battery-guard.service", "pad-desktop.service"):
        old = units / "default.target.wants" / unit
        new = units / "graphical-session.target.wants" / unit
        if not (units / unit).is_file() or not (old.is_symlink() or new.is_symlink()):
            continue
        for link in (old, new):
            if os.path.lexists(link) and not link.samefile(units / unit):
                raise RuntimeError(f"Unexpected service link at {link}")
        put(units / f"{unit}.d/maia-hyprland.conf",
            (FILES / "hyprland-service.conf").read_text(), backups)
        if not new.is_symlink():
            new.parent.mkdir(parents=True, exist_ok=True)
            new.symlink_to(Path("..") / unit)
        if old.is_symlink():
            backup(old, backups)
            old.unlink()


def scope_launchers(backups):
    # Preserve local commands and any other desktop exclusions. Discord is left
    # out on purpose: it starts minimized in both desktops.
    for rel in (
        ".config/autostart/aichat-panel.desktop",
        ".config/autostart/brave-preload.desktop",
        ".local/share/applications/maia-launcher-grid.desktop",
    ):
        path = HOME / rel
        if not path.is_file():
            continue
        text = path.read_text()
        visibility = re.search(r"^(OnlyShowIn|NotShowIn)=(.*)$", text, re.MULTILINE)
        if visibility:
            desktops = visibility[2].strip(";").split(";")
            if visibility[1] == "NotShowIn" and "KDE" not in desktops:
                desktops.append("KDE")
            elif visibility[1] == "OnlyShowIn" and "KDE" in desktops:
                desktops.remove("KDE")
            else:
                continue
            updated = visibility[1] + "=" + ";".join(desktops or ["Hyprland"]) + ";"
            text = text.replace(visibility[0], updated, 1)
        else:
            text = text.replace("[Desktop Entry]\n", "[Desktop Entry]\nNotShowIn=KDE;\n", 1)
        put(path, text, backups)

    # Migrate just the legacy MAIA commands. Leave other keybindings and startup
    # programs alone. Fresh installs already contain the replacement commands.
    changes = (
        ("hypr/config/autostart.lua",
         '    hl.exec_cmd("dbus-update-activation-environment --systemd --all")',
         '''    if os.getenv("UWSM_FINALIZE_VARNAMES") then
        hl.exec_cmd("uwsm finalize")
    else
        hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE HYPRLAND_INSTANCE_SIGNATURE")
    end'''),
        ("quickshell/powermenu/shell.qml",
         '["loginctl", "terminate-user", Quickshell.env("USER")]',
         'Quickshell.env("UWSM_FINALIZE_VARNAMES") ? ["uwsm", "stop"] : ["hyprctl", "dispatch", "exit"]'),
    )
    for rel, legacy, replacement in changes:
        path = CONFIG / rel
        if path.is_file():
            put(path, path.read_text().replace(legacy, replacement, 1), backups)


def configure(backups):
    if not shutil.which("kwriteconfig6"):
        raise RuntimeError("kwriteconfig6 is missing. Install Plasma first.")
    retire_old_plasma(backups)
    plasma_defaults(backups)
    protect_hyprland(backups)
    brave_web_apps(backups)
    window_buttons(backups)
    retire_wallpaper_helper(backups)
    solid_kitty(backups)
    scope_launchers(backups)
    scope_services(backups)
    # Install the hook last so an incomplete setup doesn't change a login.
    put(CONFIG / "plasma-workspace/env/00-maia.sh", (FILES / "00-maia.sh").read_text(), backups)


if __name__ == "__main__":
    if os.geteuid() == 0 or len(sys.argv) != 2:
        sys.exit("Run ./install.sh as your normal user.")
    configure(Path(sys.argv[1]))
