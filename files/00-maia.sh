# Sourced by startplasma before it starts the desktop. Do not source this in a
# shell profile or in UWSM. Plasma uses the same ~/.config as Hyprland, so apps
# keep one set of settings. Hyprland's UWSM env selects qt6ct; Plasma uses its own.
export QT_QPA_PLATFORMTHEME=kde

# GTK apps and Brave draw their own window buttons from GNOME's button-layout, whose
# default is close only. Plasma reads a read-only layer under the shared dconf
# database that adds minimize and maximize. Changes still go to the shared database.
if [ -r "$HOME/.config/maia-kde/dconf-profile" ]; then
  export DCONF_PROFILE="$HOME/.config/maia-kde/dconf-profile"
fi
