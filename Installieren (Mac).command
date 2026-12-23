#!/bin/bash
# Doppelklick startet die Installation von Workplace auf dem Mac · Double-click installs Workplace on macOS
cd "$(dirname "$0")" && /bin/bash ./install.sh
echo ""
read -n 1 -s -r -p "Taste drücken zum Schließen · Press any key to close"
