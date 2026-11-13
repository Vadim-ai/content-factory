#!/bin/zsh
LABEL="kz.ecar.conveyor"; launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null; rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"; echo "Локальный запуск выключен."
