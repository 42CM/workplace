#!/bin/bash
# Workplace für macOS installieren oder aktualisieren · Install or update Workplace on macOS
# Programm: ~/Applications/Workplace.app        (Programmdateien und Python-Umgebung, ein Update ersetzt nur das)
# Daten:    ~/Library/Application Support/Workplace   (Einstellungen, Kalender-Link, News, Sicherungen, Protokolle)
# Aufruf im Terminal:  sh install.sh   (oder Doppelklick auf „Installieren (Mac).command“)
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/Applications/Workplace.app"
RES="$APP/Contents/Resources"
PROG="$RES/app"
VENV="$RES/venv"
DATA="$HOME/Library/Application Support/Workplace"
step() { printf "\n\033[36m== %s\033[0m\n" "$1"; }
fail() { printf "\n\033[31mFEHLER · ERROR: %s\033[0m\n" "$1"; exit 1; }

[ "$(uname)" = "Darwin" ] || fail "Dieses Skript ist für macOS. Unter Windows: Installieren.cmd · This script is for macOS. On Windows use Installieren.cmd."
MACOS="$(sw_vers -productVersion)"
[ "${MACOS%%.*}" -ge 12 ] || fail "macOS 12 (Monterey) oder neuer nötig, gefunden $MACOS · macOS 12 or newer required."

step "Python suchen · Looking for Python"
PY=""
for c in python3.12 python3.13 python3.11 python3.10 \
         /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.11 \
         /usr/local/bin/python3.12 /usr/local/bin/python3.13 /usr/local/bin/python3.11 \
         /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
         /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 python3; do
  p="$(command -v "$c" 2>/dev/null || true)"
  [ -n "$p" ] || continue
  v="$("$p" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || true)"
  case "$v" in 3.10|3.11|3.12|3.13) PY="$p"; break;; esac
done
if [ -z "$PY" ]; then
  echo "Python 3.10 bis 3.13 fehlt. Bitte von https://www.python.org/downloads/macos/ installieren (oder: brew install python@3.12) und dieses Skript noch einmal starten."
  echo "Python 3.10 to 3.13 is missing. Please install it from https://www.python.org/downloads/macos/ (or: brew install python@3.12) and run this script again."
  exit 1
fi
echo "Python: $PY ($v)"

step "Laufendes Workplace beenden · Closing running Workplace"
pkill -f "$PROG/app_mac.py" 2>/dev/null || true
sleep 1

step "Programm kopieren · Copying program: $APP"
FIRST=0; [ -f "$PROG/app_mac.py" ] || FIRST=1
mkdir -p "$PROG" "$APP/Contents/MacOS"
rsync -a --exclude '.venv' --exclude 'venv' --exclude '__pycache__' --exclude '.git' --exclude '.github' --exclude '.githooks' \
      --exclude 'data' --exclude 'logs' --exclude 'backup' --exclude 'models' --exclude '.privat-woerter.txt' \
      --exclude 'config.json' --exclude 'state.json' --exclude 'UMZUG.txt' --exclude 'website' "$SRC/" "$PROG/"

step "Umgebung einrichten, beim ersten Mal einige Minuten · Setting up, a few minutes the first time"
[ -x "$VENV/bin/python3" ] || "$PY" -m venv "$VENV"
"$VENV/bin/python3" -m pip install --upgrade pip --disable-pip-version-check -q
"$VENV/bin/python3" -m pip install --disable-pip-version-check -r "$PROG/requirements.txt" \
  || fail "Pakete konnten nicht installiert werden. Internetverbindung prüfen und erneut starten. · Packages could not be installed."

step "Datenordner · Data folder: $DATA"
mkdir -p "$DATA/data" "$DATA/logs" "$DATA/backup" "$DATA/models" "$DATA/routinen"
if [ ! -f "$DATA/config.json" ]; then
  # neue Einstellungen nur, wenn noch keine da sind; die Update-Quelle zeigt auf diesen Ordner
  "$VENV/bin/python3" -c 'import json,sys; json.dump({"vault_path": "", "app": {"update_source": sys.argv[2]}}, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)' \
    "$DATA/config.json" "$SRC"
  echo "Neue config.json angelegt · New config.json created"
fi
[ -f "$DATA/aliases.json" ] || { [ -f "$PROG/vorlagen/aliases.json" ] && cp "$PROG/vorlagen/aliases.json" "$DATA/aliases.json"; } || true

step "App-Symbol und Starter · App icon and launcher"
cat > "$APP/Contents/MacOS/Workplace" <<'EOS'
#!/bin/bash
C="$(cd "$(dirname "$0")/.." && pwd)"
export WORKPLACE_BUNDLE="$(cd "$C/.." && pwd)"
PY="$C/Resources/venv/bin/python3"
# Auf Apple-Chips immer nativ starten: per Finder gestartete Skript-Apps laufen sonst unter Rosetta (x86_64)
if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ]; then
  exec /usr/bin/arch -arm64 "$PY" "$C/Resources/app/app_mac.py" "$@"
fi
exec "$PY" "$C/Resources/app/app_mac.py" "$@"
EOS
chmod +x "$APP/Contents/MacOS/Workplace"
VER="$(cat "$PROG/version.txt" 2>/dev/null || echo 2)"
cat > "$APP/Contents/Info.plist" <<EOP
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
 <key>CFBundleName</key><string>Workplace</string>
 <key>LSRequiresNativeExecution</key><true/>
 <key>CFBundleDisplayName</key><string>Workplace</string>
 <key>CFBundleIdentifier</key><string>de.workplace.app</string>
 <key>CFBundleExecutable</key><string>Workplace</string>
 <key>CFBundleIconFile</key><string>Workplace</string>
 <key>CFBundlePackageType</key><string>APPL</string>
 <key>CFBundleShortVersionString</key><string>$VER</string>
 <key>LSMinimumSystemVersion</key><string>12.0</string>
 <key>NSHighResolutionCapable</key><true/>
 <key>NSMicrophoneUsageDescription</key><string>Workplace nimmt Diktate auf und schreibt sie auf deinem Mac mit. · Workplace records dictation and transcribes it on your Mac.</string>
</dict></plist>
EOP
if [ -f "$PROG/assets/icon.png" ] && command -v iconutil >/dev/null; then
  T="$(mktemp -d)/Workplace.iconset"; mkdir -p "$T"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$PROG/assets/icon.png" --out "$T/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) "$PROG/assets/icon.png" --out "$T/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$T" -o "$RES/Workplace.icns" && echo "Symbol · Icon: ok"
fi
# Die Dateien kamen aus einem heruntergeladenen Zip und tragen die Download-Markierung; für die hier selbst gebaute App entfernen,
# sonst blockiert macOS den Start. Betrifft nur ~/Applications/Workplace.app.
xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true
touch "$APP"

# Autostart nur bei der ersten Installation oder wenn er schon an ist
LA="$HOME/Library/LaunchAgents/de.workplace.app.plist"
if [ "$FIRST" = "1" ] || [ -f "$LA" ]; then
  mkdir -p "$(dirname "$LA")"
  cat > "$LA" <<EOL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>Label</key><string>de.workplace.app</string>
<key>ProgramArguments</key><array><string>open</string><string>-n</string><string>$APP</string><string>--args</string><string>--hidden</string></array>
<key>RunAtLoad</key><true/></dict></plist>
EOL
  echo "Autostart: an · on"
fi

step "Starten · Starting"
open "$APP"
echo ""
printf "\033[32mFertig. work/place liegt unter ~/Applications/Workplace.app. · Done.\033[0m\n"
echo "Tipp: work/place aus dem Programme-Ordner ins Dock ziehen. · Tip: drag work/place into the Dock."
echo "Symbol in der Menüleiste oben rechts: Spickzettel, Aufnahme, Einstellungen, Beenden."
echo "Beim ersten Diktat fragt macOS nach dem Mikrofon. Für die Tastenkürzel ⌃⌥ Leertaste/N/C/H unter"
echo "Systemeinstellungen › Datenschutz & Sicherheit › Bedienungshilfen „work/place“ (bzw. „Python“) erlauben."
echo "Protokoll bei Problemen · Log: $DATA/logs/app.log"
echo ""
# KI: Workplace arbeitet mit Claude. Hier nur ein Hinweis, installiert wird in der App (Einstellungen › KI & Aufnahme), mit Zustimmung.
if command -v claude >/dev/null 2>&1 || [ -x "$HOME/.local/bin/claude" ] || [ -x /opt/homebrew/bin/claude ] || [ -x /usr/local/bin/claude ]; then
  echo "KI: Claude Code ist installiert. Die App prüft beim Start die Anmeldung. · AI: Claude Code is installed."
else
  printf "\033[33mKI: work/place arbeitet mit Claude (bezahltes Abo, Pro oder höher). Claude Code fehlt noch.\033[0m\n"
  echo "    Der Assistent installiert es mit einem Klick, danach einmal im Browser anmelden. · AI: the assistant installs Claude Code with one click, then you sign in once."
fi
