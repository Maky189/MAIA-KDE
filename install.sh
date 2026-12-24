#!/usr/bin/env bash
# MAIA-KDE installer: adds KDE Plasma (Wayland) next to MAIA's Hyprland on the same login.
#
#   ./install.sh                  full system upgrade and Plasma, then set up both sessions
#   ./install.sh --configure-only only set up the two sessions (Plasma already installed)
#   ./install.sh --yes            let pacman continue without asking
#
# Existing files are never lost: anything that gets replaced is copied to
# ~/.maia-backup/<date>/ first. Running the script again is safe.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP="$HOME/.maia-backup/$(date +%Y%m%d-%H%M%S)"
CONFIGURE_ONLY=0 YES=0
for a in "$@"; do
  case "$a" in
    --configure-only) CONFIGURE_ONLY=1 ;;
    -y|--yes) YES=1 ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $a"; exit 1 ;;
  esac
done

c_blue=$'\e[1;34m' c_green=$'\e[1;32m' c_yellow=$'\e[1;33m' c_red=$'\e[1;31m' c_off=$'\e[0m'
step() { printf '\n%s==>%s %s\n' "$c_blue" "$c_off" "$*"; }
ok()   { printf '%s  ok%s %s\n' "$c_green" "$c_off" "$*"; }
warn() { printf '%s  !!%s %s\n' "$c_yellow" "$c_off" "$*"; }
die()  { printf '%s  xx%s %s\n' "$c_red" "$c_off" "$*"; exit 1; }
pkglist() { grep -vE '^\s*(#|$)' "$1"; }

[ "$(id -u)" -ne 0 ] || die "Run this as your normal user, not root (it asks for sudo when needed)."
command -v pacman >/dev/null || die "MAIA-KDE needs Arch Linux or an Arch based distro."
[ -d "$HOME/.config/hypr" ] || warn "No Hyprland config found. MAIA-KDE is made to sit next to MAIA (github.com/Maky189/MAIA)."
# Brave and other Chromium apps delete the website sign-ins they cannot decrypt when
# they start with the keyring locked. MAIA makes signing in unlock it.
if [ -f /etc/pam.d/greetd ] && ! grep -q pam_gnome_keyring /etc/pam.d/greetd; then
  warn "Signing in does not unlock GNOME Keyring. Run MAIA's install.sh, or add pam_gnome_keyring to /etc/pam.d/greetd."
fi

if [ "$CONFIGURE_ONLY" = 0 ]; then
  mapfile -t packages < <(pkglist "$REPO/packages.txt")
  [ "${#packages[@]}" -gt 0 ] || die "Missing package list."
  # One transaction, so Plasma never lands on a partly upgraded system. The login
  # screen, snapshots and hardware setup are left exactly as they are.
  step "Full system upgrade and Plasma Wayland (keeping your login screen)"
  flags=(--needed)
  if [ "$YES" = 1 ]; then flags+=(--noconfirm); fi
  sudo pacman -Syu "${flags[@]}" "${packages[@]}"
  [ -x /usr/bin/startplasma-wayland ] || die "Plasma was not installed."
fi

step "Plasma next to Hyprland, sharing your apps and settings"
python3 -I "$REPO/configure.py" "$BACKUP"
ok "Both desktops share ~/.config. Log out fully before switching desktops."

step "Done"
if [ -d "$BACKUP" ]; then echo "  Your old files are in $BACKUP"; fi
echo "  Reboot and choose Plasma or Hyprland (uwsm-managed) at login."
