"""Run with python3 tests/test_kde.py on a system with Plasma installed. No root or live session needed."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
OLD_HOOK = 'export XDG_CONFIG_HOME="$HOME/.config/maia-plasma"\n'


class DesktopTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / ".config"
        self.old = self.config / "maia-plasma"
        self.env = {
            "HOME": tmp.name, "PATH": f"{tmp.name}/bin:/usr/bin",
            "XDG_RUNTIME_DIR": tmp.name, "XDG_CONFIG_HOME": str(self.config),
            "GIO_USE_VFS": "local", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
        }
        # Any unexpected package operation fails, even on a machine with cached sudo.
        for cmd in ("sudo", "pacman", "brave"):
            self.write("bin/" + cmd, "#!/bin/sh\nexit 42\n").chmod(0o755)

    def write(self, rel, contents):
        path = self.home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)
        return path

    def run_command(self, *cmd, **extra):
        return subprocess.check_output(cmd, env=self.env | extra, cwd=self.home, text=True)

    def configure(self, **extra):
        return self.run_command(REPO / "install.sh", "--configure-only", **extra)

    def maia(self):
        """The MAIA files this setup works on, as MAIA's installer leaves them."""
        for name, command in (("aichat-panel", "quickshell -p chat"), ("brave-preload", "brave-gamewatch"),
                              ("discord-minimized", "/usr/bin/discord --start-minimized")):
            self.write(f".config/autostart/{name}.desktop",
                       f"[Desktop Entry]\nType=Application\nName={name}\nExec={command}\n")
        self.write(".local/share/applications/maia-launcher-grid.desktop",
                   "[Desktop Entry]\nType=Application\nName=Applications\nExec=launcher-toggle grid\n")
        self.write(".config/uwsm/env", 'export XCURSOR_THEME=Bibata-Modern-Ice\nexport XCURSOR_SIZE=24\n')
        return self.write(".config/kitty/kitty.conf", "background_opacity 0.78\ninclude themes/noctalia.conf\n")

    def read(self, file, *groups, key):
        args = ["kreadconfig6", "--file", self.config / file]
        for group in groups:
            args += ["--group", group]
        return self.run_command(*args, "--key", key).strip()

    def backups(self, rel):
        return list(self.home.glob(f".maia-backup/*/{rel}"))

    def first_version(self):
        """What the first Plasma setup left behind: its own XDG_CONFIG_HOME."""
        self.write(".config/kdeglobals", "[General]\nColorScheme=noctalia\n")
        self.write(".config/Code/User/settings.json", "local settings")
        self.write(".config/plasma-workspace/env/00-maia.sh", OLD_HOOK)
        self.write(".config/dconf/maia_plasma", "db")
        self.write(".config/maia-plasma/kdeglobals", "[General]\nColorScheme=BreezeDark\n")
        self.write(".config/maia-plasma/mimeapps.list", "[Default Applications]\n")
        self.write(".config/maia-plasma/kdedefaults/package", "org.kde.breezedark.desktop")
        self.write(".config/maia-plasma/kwinoutputconfig.json", "[tv]")
        self.write(".config/maia-plasma/plasma-org.kde.plasma.desktop-appletsrc", "[panel]")
        (self.old / "Code").symlink_to("../Code")

    def test_fresh_install(self):
        kitty = self.maia()
        self.configure()
        self.assertFalse(self.old.exists())
        hook = (self.config / "plasma-workspace/env/00-maia.sh").read_text()
        self.assertNotIn("XDG_CONFIG_HOME", hook)
        # Plasma's window buttons come from a read-only layer under the shared dconf database.
        self.assertIn('export DCONF_PROFILE="$HOME/.config/maia-kde/dconf-profile"', hook)
        profile = self.config / "maia-kde/dconf-profile"
        self.assertTrue(profile.read_text().startswith("user-db:user\n"))
        layout = ["gsettings", "get", "org.gnome.desktop.wm.preferences", "button-layout"]
        theme = ["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"]
        self.assertEqual(self.run_command(*layout).strip(), "'appmenu:close'")
        self.assertEqual(self.run_command(*layout, DCONF_PROFILE=str(profile)).strip(),
                         "'appmenu:minimize,maximize,close'")
        self.assertEqual(self.run_command(*theme, DCONF_PROFILE=str(profile)), self.run_command(*theme))
        entries = list((self.config / "autostart").glob("*.desktop"))
        entries.append(self.home / ".local/share/applications/maia-launcher-grid.desktop")
        self.run_command("desktop-file-validate", *entries)
        for entry in entries:
            if entry.name == "discord-minimized.desktop":
                self.assertNotIn("ShowIn=", entry.read_text())  # starts in both desktops
            else:
                self.assertIn("NotShowIn=KDE;", entry.read_text())
        self.assertFalse((self.config / "autostart/maia-plasma-wallpaper.desktop").exists())
        self.assertEqual(self.read("baloofilerc", "General", key="exclude folders"), f"{self.home}/Games/")
        self.assertEqual(self.read("kwalletrc", "Wallet", key="Enabled"), "false")
        self.assertEqual(self.read("kded5rc", "Module-gtkconfig", key="autoload"), "false")
        self.assertEqual(self.read("kcminputrc", "Mouse", key="cursorTheme"), "Bibata-Modern-Ice")
        self.assertIn("--password-store=gnome-libsecret", (self.config / "brave-flags.conf").read_text())
        plasma_mime = (self.config / "kde-mimeapps.list").read_text()
        self.assertIn("inode/directory=org.kde.dolphin.desktop;", plasma_mime)
        self.assertIn("x-scheme-handler/https=brave-browser.desktop;", plasma_mime)
        self.assertFalse((self.config / "kdeglobals").exists())
        # Kitty is solid in Plasma only, through a file named after the desktop.
        self.assertIn("background_opacity 1.0", (self.config / "kitty/desktop-KDE.conf").read_text())
        self.configure()
        self.assertEqual(kitty.read_text().count("globinclude desktop-${XDG_CURRENT_DESKTOP}.conf"), 1)
        self.assertTrue(kitty.read_text().startswith("background_opacity 0.78\n"))

    def test_brave_web_apps_get_the_keyring_flag(self):
        if not Path("/usr/bin/brave").is_file():
            self.skipTest("brave-bin is not installed")
        app = self.write(".local/share/applications/brave-abc-Default.desktop",
                         "[Desktop Entry]\nExec=/opt/brave-bin/brave --profile-directory=Default --app-id=abc\n"
                         "\n[Desktop Action New]\nExec=/opt/brave-bin/brave --app-id=abc \"--x=1\"\n")
        other = self.write(".local/share/applications/brave-browser-beta.desktop",
                           "[Desktop Entry]\nExec=/opt/brave-bin/brave-beta %U\n")
        icon = self.write("Desktop/brave-def-Default.desktop", "[Desktop Entry]\nExec=/opt/brave-bin/brave --app-id=def\n")
        icon.chmod(0o755)
        (self.home / "Desktop/brave-abc-Default.desktop").symlink_to(app)
        self.configure()
        self.assertEqual(icon.read_text(), "[Desktop Entry]\nExec=/usr/bin/brave --app-id=def\n")
        self.assertEqual(icon.stat().st_mode & 0o777, 0o755)
        self.assertTrue((self.home / "Desktop/brave-abc-Default.desktop").is_symlink())
        self.assertEqual(app.read_text().count("Exec=/usr/bin/brave --"), 2)
        self.assertNotIn("/opt/brave-bin/brave ", app.read_text())
        self.assertIn("Exec=/opt/brave-bin/brave-beta %U", other.read_text())
        self.assertIn("CHROME_WRAPPER=/usr/bin/brave\n", (self.config / "environment.d/brave-wrapper.conf").read_text())
        before = app.read_text()
        self.configure()
        self.assertEqual(app.read_text(), before)

    def test_moves_back_from_first_version(self):
        self.first_version()
        startup = self.write(".config/hypr/config/autostart.lua",
                             '    hl.exec_cmd("dbus-update-activation-environment --systemd --all")\n-- custom\n')
        menu = self.write(".config/quickshell/powermenu/shell.qml",
                          'cmd: ["loginctl", "terminate-user", Quickshell.env("USER")]')
        launcher = self.write(".config/autostart/brave-preload.desktop",
                              "[Desktop Entry]\nType=Application\nName=Test\nExec=custom\nNotShowIn=GNOME;\n")
        flags = self.write(".config/brave-flags.conf", "--enable-features=Test")
        self.configure()
        # Plasma's own files come back to ~/.config; the shared ones stay as they were.
        self.assertEqual((self.config / "kwinoutputconfig.json").read_text(), "[tv]")
        self.assertEqual((self.config / "plasma-org.kde.plasma.desktop-appletsrc").read_text(), "[panel]")
        self.assertEqual((self.config / "kdeglobals").read_text(), "[General]\nColorScheme=noctalia\n")
        self.assertEqual((self.config / "Code/User/settings.json").read_text(), "local settings")
        self.assertFalse((self.config / "kdedefaults").exists())
        self.assertFalse(os.path.lexists(self.old))
        self.assertFalse((self.config / "dconf/maia_plasma").exists())
        self.assertTrue(self.backups(".config/maia-plasma/kwinoutputconfig.json"))
        self.assertTrue(self.backups(".config/dconf/maia_plasma"))
        self.assertTrue(self.backups(".config/plasma-workspace/env/00-maia.sh"))
        self.assertNotIn("XDG_CONFIG_HOME", (self.config / "plasma-workspace/env/00-maia.sh").read_text())
        self.assertEqual(flags.read_text(), "--enable-features=Test\n# Same keyring in Hyprland and Plasma,"
                         " so logins survive switching.\n--password-store=gnome-libsecret\n")
        self.assertIn("uwsm finalize", startup.read_text())
        self.assertIn("-- custom", startup.read_text())
        self.assertIn('["uwsm", "stop"]', menu.read_text())
        self.assertIn("Exec=custom\nNotShowIn=GNOME;KDE;", launcher.read_text())

        # Re-running keeps Plasma preferences, but never lets KWallet back in.
        self.run_command("kwriteconfig6", "--file", self.config / "kcminputrc", "--group", "Mouse",
                         "--key", "cursorTheme", "Custom")
        self.run_command("kwriteconfig6", "--file", self.config / "kwalletrc", "--group", "Wallet",
                         "--key", "Enabled", "true")
        (self.config / "kde-mimeapps.list").write_text("custom associations")
        self.configure()
        self.assertEqual(self.read("kcminputrc", "Mouse", key="cursorTheme"), "Custom")
        self.assertEqual(self.read("kwalletrc", "Wallet", key="Enabled"), "false")
        self.assertEqual((self.config / "kde-mimeapps.list").read_text(), "custom associations")
        self.assertEqual(flags.read_text().count("--password-store"), 1)

    def test_run_from_first_version_session(self):
        self.first_version()
        out = self.configure(XDG_CONFIG_HOME=str(self.old))
        self.assertIn("until this Plasma session logs out", out)
        self.assertEqual((self.config / "kwinoutputconfig.json").read_text(), "[tv]")
        self.assertTrue(self.old.is_dir())
        self.configure()
        self.assertFalse(os.path.lexists(self.old))

    @unittest.skipUnless(shutil.which("ksecretd"), "KWallet not installed")
    def test_gnome_keyring_keeps_secret_service(self):
        def bus_names():
            return self.run_command("dbus-run-session", "--", "sh", "-c", '''
                /usr/bin/ksecretd >/dev/null 2>&1 & sleep 2
                dbus-send --session --print-reply --dest=org.freedesktop.DBus / org.freedesktop.DBus.ListNames
                kill $! 2>/dev/null || true''')
        # Out of the box KWallet takes the name GNOME Keyring serves in Hyprland.
        self.assertIn('"org.freedesktop.secrets"', bus_names())
        self.configure()
        self.assertNotIn('"org.freedesktop.secrets"', bus_names())

    def test_each_desktop_keeps_its_wallpaper(self):
        # An earlier version copied Noctalia's wallpaper into Plasma at every login.
        helper = self.write(".local/bin/maia-plasma-wallpaper", "#!/bin/sh\n")
        entry = self.write(".config/autostart/maia-plasma-wallpaper.desktop",
                           "[Desktop Entry]\nType=Application\nName=Old\nExec=old\nOnlyShowIn=KDE;\n")
        noctalia = self.write(".local/state/noctalia/settings.toml", '[wallpaper.last]\npath = "x.jpg"\n')
        self.configure()
        self.assertFalse(os.path.lexists(helper))
        self.assertFalse(os.path.lexists(entry))
        self.assertTrue(self.backups(".local/bin/maia-plasma-wallpaper"))
        self.assertTrue(self.backups(".config/autostart/maia-plasma-wallpaper.desktop"))
        self.assertEqual(noctalia.read_text(), '[wallpaper.last]\npath = "x.jpg"\n')

    def test_service_scope(self):
        units = self.config / "systemd/user"
        old = units / "default.target.wants"
        old.mkdir(parents=True)
        for name in ("battery-guard", "pad-desktop", "unrelated"):
            service = self.write(f".config/systemd/user/{name}.service", "[Service]\nExecStart=/usr/bin/true\n")
            if name != "pad-desktop":
                (old / service.name).symlink_to(service)
        self.configure()
        self.configure()
        active = units / "graphical-session.target.wants"
        self.assertTrue((active / "battery-guard.service").samefile(units / "battery-guard.service"))
        self.assertFalse((old / "battery-guard.service").exists())
        self.assertFalse((active / "pad-desktop.service").exists())
        self.assertTrue((old / "unrelated.service").is_symlink())
        self.run_command("systemd-analyze", "--user", "verify", units / "battery-guard.service",
                         "graphical-session.target", SYSTEMD_UNIT_PATH=f"{units}:")
        rule = (units / "battery-guard.service.d/maia-hyprland.conf").read_text()
        condition = next(line for line in rule.splitlines() if line.startswith("ConditionEnvironment="))
        for desktop, expected in (("KDE", 1), ("Hyprland", 0)):
            result = subprocess.run(["systemd-analyze", "--user", "condition", condition],
                                    env=self.env | {"XDG_CURRENT_DESKTOP": desktop}, capture_output=True)
            self.assertEqual(result.returncode, expected)

    def test_upgrade_path(self):
        self.write("bin/sudo", '#!/bin/sh\nprintf "%s\\n" "$@" > "$HOME/command"\nexit 42\n')
        with self.assertRaises(subprocess.CalledProcessError) as error:
            self.run_command(REPO / "install.sh")
        self.assertEqual(error.exception.returncode, 42)
        args = (self.home / "command").read_text().splitlines()
        self.assertEqual(args[:3], ["pacman", "-Syu", "--needed"])
        self.assertIn("plasma-desktop", args)
        self.assertIn("xdg-desktop-portal-kde", args)
        self.assertTrue(set(args).isdisjoint({"--noconfirm", "plasma-meta", "sddm", "plasma-login-manager"}))
        self.assertFalse(self.config.exists())


if __name__ == "__main__":
    unittest.main()
