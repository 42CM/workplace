# Workplace installieren oder aktualisieren
# Programm:  %LOCALAPPDATA%\Programs\Workplace
# Daten:     %LOCALAPPDATA%\Workplace   (Einstellungen, Kalender-Link, News, Sicherungen, Protokolle)
# Aufruf:    im Textfenster ohne Angaben. Das Installationsfenster (install_window.ps1) gibt eine Statusdatei mit und stellt die Frage nach Python selbst.
param([string]$StatusFile = "", [switch]$InstallPython, [switch]$NoAutostart)
$ErrorActionPreference = "Stop"
$Src  = Split-Path -Parent $MyInvocation.MyCommand.Path
$Prog = Join-Path $env:LOCALAPPDATA "Programs\Workplace"
$Data = Join-Path $env:LOCALAPPDATA "Workplace"
# bis 2.0.36 hießen Programm- und Datenordner „Briefing Cockpit“: werden beim ersten Mal umgezogen (nichts wird gelöscht)
$ProgBC = Join-Path $env:LOCALAPPDATA "Programs\Briefing Cockpit"
$DataBC = Join-Path $env:LOCALAPPDATA "Briefing Cockpit"
function Report($kind, $text) { if ($StatusFile) { [IO.File]::AppendAllText($StatusFile, "$kind|$("$text" -replace '\s+', ' ')`r`n", (New-Object Text.UTF8Encoding $false)) } }
function Step($t) { Write-Host ""; Write-Host "== $t" -ForegroundColor Cyan; Report "step" $t }
if ($StatusFile) { try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } catch {} }

try {
Step "Python suchen · Looking for Python"
$py = $null
foreach ($v in "3.12", "3.13", "3.11", "3.10") {
    try {
        $p = & py "-$v" -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $p) { $py = "$p".Trim(); break }
    } catch {}
}
if (-not $py) {
    $c = Get-Command python -ErrorAction SilentlyContinue
    if ($c -and $c.Source -notmatch "WindowsApps") {
        $ver = & $c.Source -c "import sys; print('%d.%d' % sys.version_info[:2])"
        if (@("3.10", "3.11", "3.12", "3.13") -contains "$ver".Trim()) { $py = $c.Source }
    }
}
if (-not $py) {
    if ($StatusFile -and -not $InstallPython) { Report "python" ""; exit 3 }
    if (-not $InstallPython) {
        Write-Host "Python 3.12 fehlt. Soll ich es mit winget installieren? (J/N) · Python 3.12 is missing. Install it with winget? (Y/N)" -ForegroundColor Yellow
        if ((Read-Host) -notmatch '^[jJyY]') { throw "Ohne Python 3.10 bis 3.13 geht es nicht. · Python 3.10 to 3.13 is required." }
    }
    Step "Python 3.12 installieren · Installing Python 3.12"
    if (Get-Command winget -ErrorAction SilentlyContinue) { winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements }
    $new = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
    if (-not (Test-Path $new)) { throw "Python ließ sich nicht automatisch installieren. Lade Python 3.12 von www.python.org herunter, installiere es und starte Installieren.cmd noch einmal. · Python could not be installed automatically. Download Python 3.12 from www.python.org, install it and run Installieren.cmd again." }
    $py = "$(& $new -c "import sys; print(sys.executable)")".Trim()
}
Write-Host "Python: $py"

Step "Laufendes Workplace beenden · Closing running Workplace"
# nur Python-Prozesse auf dem Cockpit-Port beenden, nie ein fremdes Programm, das zufällig denselben Port nutzt
try { Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $pp = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue; if ($pp -and $pp.ProcessName -like 'python*') { Stop-Process -Id $pp.Id -Force -ErrorAction SilentlyContinue } } } catch {}
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match '(Briefing Cockpit|Workplace)\\app\.py|cockpit\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-Process -Name Workplace -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq "$Prog\Workplace.exe" } | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1

if ((Test-Path $DataBC) -and -not (Test-Path $Data)) {
    Step "Datenordner umbenennen: Briefing Cockpit -> Workplace · Renaming data folder: Briefing Cockpit -> Workplace"
    # Das Fenster der App (WebView2) kann noch kurz Dateien im Datenordner offen halten
    Get-CimInstance Win32_Process -Filter "Name = 'msedgewebview2.exe'" | Where-Object { $_.CommandLine -like "*$DataBC*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    $moved = $false
    for ($i = 0; $i -lt 6 -and -not $moved; $i++) {
        Start-Sleep -Seconds 2
        try { Rename-Item -Path $DataBC -NewName "Workplace" -ErrorAction Stop; $moved = $true } catch {}
    }
    if (-not $moved) { throw "Der Datenordner $DataBC ist noch in Gebrauch. Bitte den PC neu starten und Installieren.cmd noch einmal ausführen. Es wurde nichts verändert." }
    Write-Host "Einstellungen, Bilder, Sprachmodelle und Sicherungen liegen jetzt in $Data"
}

Step "Programm kopieren · Copying program: $Prog"
$firstInstall = -not (Test-Path "$Prog\app.py")
New-Item -ItemType Directory -Force -Path $Prog | Out-Null
robocopy "$Src" "$Prog" /E /XD .venv __pycache__ .git .github .githooks data logs backup models /XF .privat-woerter.txt config.json state.json UMZUG.txt /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Kopieren fehlgeschlagen (robocopy $LASTEXITCODE)." }

Step "Umgebung einrichten, beim ersten Mal einige Minuten · Setting up, a few minutes the first time"
$venv = Join-Path $Prog ".venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) { & $py -m venv "$venv" }
& "$venv\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check -q
& "$venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r (Join-Path $Prog "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Pakete konnten nicht installiert werden. Internetverbindung prüfen und erneut starten. · Packages could not be installed. Check the internet connection and run again." }

Step "Daten übernehmen · Taking over data: $Data"
New-Item -ItemType Directory -Force -Path "$Data\data", "$Data\logs", "$Data\backup", "$Data\models" | Out-Null
New-Item -ItemType Directory -Force -Path "$Data\routinen" | Out-Null
if (-not (Test-Path "$Data\config.json")) {
    '{ "vault_path": "" }' | Set-Content -Encoding UTF8 "$Data\config.json"
    Write-Host "Neue config.json angelegt. Vault-Ordner und Kalender richtest du mit Claude oder in der App unter Einstellungen ein."
}
if (-not (Test-Path "$Data\aliases.json") -and (Test-Path "$Prog\vorlagen\aliases.json")) {
    Copy-Item "$Prog\vorlagen\aliases.json" "$Data\aliases.json"
}


Step "Alte Verknüpfungen „Briefing Cockpit“ ersetzen · Replacing old “Briefing Cockpit” shortcuts"
$startup = [Environment]::GetFolderPath("Startup")
$hadAutostartBC = Test-Path "$startup\Briefing Cockpit.lnk"
foreach ($l in (Join-Path ([Environment]::GetFolderPath("Programs")) "Briefing Cockpit.lnk"), (Join-Path ([Environment]::GetFolderPath("Desktop")) "Briefing Cockpit.lnk"), "$startup\Briefing Cockpit.lnk") {
    if (Test-Path $l) { Remove-Item $l; Write-Host "ersetzt: $l" }
}
if ((Test-Path "$ProgBC\app.py") -and -not (Test-Path "$ProgBC (alt)")) {
    Rename-Item -Path $ProgBC -NewName "Briefing Cockpit (alt)"
    Write-Host "Alter Programmordner bleibt als Rückfall: $ProgBC (alt). Löschen kannst du ihn, wenn work/place läuft."
}

Step "Verknüpfungen anlegen · Creating shortcuts"
$ws = New-Object -ComObject WScript.Shell
$pyw = "$venv\Scripts\pythonw.exe"
$ico = "$Prog\assets\icon.ico"
# eigener Starter Workplace.exe (Logo und Name im Task-Manager statt Python); ohne csc bleibt es bei pythonw.exe
$starter = "$Prog\Workplace.exe"; $target = $pyw; $appArg = "`"$Prog\app.py`""
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) { $csc = Join-Path $env:WINDIR "Microsoft.NET\Framework\v4.0.30319\csc.exe" }
if ((Test-Path $csc) -and (Test-Path "$Prog\starter\Workplace.cs")) {
    & $csc /nologo /target:winexe /optimize+ /r:System.Windows.Forms.dll "/win32icon:$ico" "/out:$starter" "$Prog\starter\Workplace.cs" | Out-Null
    if ($LASTEXITCODE -eq 0 -and (Test-Path $starter)) { $target = $starter; $appArg = ""; Write-Host "Starter · Launcher: $starter" }
    else { Write-Host "Hinweis · Note: Workplace.exe nicht gebaut, Start über Python." }
}
# Verknüpfung bekommt die App-Kennung Workplace.Desktop (wie app.py): Taskleiste zeigt dann Symbol und Namen von Workplace statt Python,
# und Anheften heftet Workplace an, nicht pythonw.exe
$wpLnkOk = $true
try {
Add-Type -ErrorAction Stop -TypeDefinition @"
using System; using System.Runtime.InteropServices;
public static class WpLnk {
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IPropertyStore {
    [PreserveSig] int GetCount(out uint c); [PreserveSig] int GetAt(uint i, out PROPERTYKEY k);
    [PreserveSig] int GetValue(ref PROPERTYKEY k, IntPtr v); [PreserveSig] int SetValue(ref PROPERTYKEY k, ref PROPVARIANT v); [PreserveSig] int Commit();
  }
  [StructLayout(LayoutKind.Sequential, Pack = 4)] public struct PROPERTYKEY { public Guid fmtid; public uint pid; }
  [StructLayout(LayoutKind.Explicit, Size = 24)] public struct PROPVARIANT { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = true)]
  static extern int SHGetPropertyStoreFromParsingName(string path, IntPtr bc, int flags, ref Guid riid, [MarshalAs(UnmanagedType.Interface)] out IPropertyStore ps);
  public static void SetId(string lnk, string id) {
    Guid g = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"); IPropertyStore ps;
    int hr = SHGetPropertyStoreFromParsingName(lnk, IntPtr.Zero, 2, ref g, out ps); if (hr != 0) Marshal.ThrowExceptionForHR(hr);
    PROPERTYKEY k = new PROPERTYKEY(); k.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"); k.pid = 5;
    PROPVARIANT v = new PROPVARIANT(); v.vt = 31; v.p = Marshal.StringToCoTaskMemUni(id);
    try { hr = ps.SetValue(ref k, ref v); if (hr != 0) Marshal.ThrowExceptionForHR(hr); hr = ps.Commit(); if (hr != 0) Marshal.ThrowExceptionForHR(hr); }
    finally { Marshal.FreeCoTaskMem(v.p); Marshal.ReleaseComObject(ps); }
  }
}
"@
} catch { $wpLnkOk = $false }
function Lnk($path, $arguments) {
    $s = $ws.CreateShortcut($path); $s.TargetPath = $target; $s.Arguments = $arguments
    $s.WorkingDirectory = $Prog; $s.IconLocation = $ico; $s.Description = "work/place"; $s.Save()
    if ($wpLnkOk) { try { [WpLnk]::SetId($path, "Workplace.Desktop") } catch { Write-Host "Hinweis · Note: App-Kennung nicht gesetzt ($path)" } }
}
Lnk (Join-Path ([Environment]::GetFolderPath("Programs")) "Workplace.lnk") $appArg
Lnk (Join-Path ([Environment]::GetFolderPath("Desktop")) "Workplace.lnk") $appArg
# Autostart nur bei der ersten Installation oder wenn er schon an ist: ein abgeschalteter Autostart bleibt aus
if (($firstInstall -and -not $NoAutostart -and -not (Test-Path "$ProgBC (alt)")) -or $hadAutostartBC -or (Test-Path "$startup\Workplace.lnk")) {
    Lnk "$startup\Workplace.lnk" ("$appArg --hidden".Trim())
    Write-Host "Startmenü, Desktop und Autostart"
} else { Write-Host "Startmenü und Desktop (Autostart bleibt aus, wie eingestellt)" }

Step "Starten · Starting"
if ($target -eq $starter) { Start-Process $starter -WorkingDirectory $Prog } else { Start-Process $pyw -ArgumentList "`"$Prog\app.py`"" -WorkingDirectory $Prog }
Write-Host ""
Write-Host "Fertig. work/place startet jetzt. · Done. work/place starts now." -ForegroundColor Green
Write-Host "Symbol unten rechts: Klick zeigt das Schwebefenster, Rechtsklick das Menü."
Write-Host "Protokoll bei Problemen: $Data\logs\app.log"
Write-Host "War work/place schon an der Taskleiste angeheftet: einmal lösen und neu anheften. · If work/place was pinned to the taskbar: unpin it once and pin it again."
Write-Host ""
Write-Host "Beim ersten Öffnen führt dich ein Assistent durch die Einrichtung, zuerst wählst du die Sprache. · On first launch an assistant guides you through setup, starting with the language." -ForegroundColor Cyan
Write-Host ""
# KI: Workplace arbeitet mit Claude. Hier nur ein Hinweis, installiert wird in der App (Einstellungen › KI & Aufnahme), mit Zustimmung.
$cc = (Get-Command claude -ErrorAction SilentlyContinue) -or (Test-Path "$env:USERPROFILE\.local\bin\claude.exe") -or (Test-Path "$env:APPDATA\npm\claude.cmd")
if ($cc) { Write-Host "KI: Claude Code ist installiert. Die App prüft beim Start die Anmeldung. · AI: Claude Code is installed. The app checks the sign-in at startup." }
else {
    Write-Host "KI: work/place arbeitet mit Claude (bezahltes Abo, Pro oder höher). Claude Code fehlt noch." -ForegroundColor Yellow
    Write-Host "    Der Assistent installiert es mit einem Klick, danach einmal im Browser anmelden. · AI: work/place works with Claude (paid plan). The assistant installs Claude Code with one click, then you sign in once in the browser."
}
Report "done" ""
}
catch {
    Write-Host ""
    Write-Host ("FEHLER: " + $_.Exception.Message) -ForegroundColor Red
    Report "error" $_.Exception.Message
    Write-Host "Bitte das Fenster abfotografieren oder den Text an Claude geben. · Please take a photo of this window or pass the text to Claude."
    exit 1
}
