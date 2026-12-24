# Installationsfenster für Windows. Installieren.cmd öffnet es, die Arbeit macht install.ps1 im Hintergrund.
# install.ps1 schreibt Zeilen der Form art|text in eine Statusdatei (step, python, error, done), dieses Fenster liest sie mit.
# Lässt sich das Fenster nicht öffnen (z. B. durch Vorgaben der IT), läuft die Installation wie bisher im Textfenster.
# -Language de oder en: Sprache festlegen, sonst gilt die von Windows.
# -Auto: ohne Klicks durchlaufen und jede Seite als Bild in den Ordner -Shots legen (für die Prüfung auf GitHub).
param([switch]$Auto, [string]$Shots = "", [string]$Language = "")
$ErrorActionPreference = "Stop"
$Src = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:Code = 0

try {
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
if (-not $Language) { $Language = [Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName }
$German = $Language -eq "de"
function T($de, $en) { if ($German) { $de } else { $en } }
$Prog = Join-Path $env:LOCALAPPDATA "Programs\Workplace"
$Data = Join-Path $env:LOCALAPPDATA "Workplace"
$Update = Test-Path "$Prog\app.py"
$Version = "$(Get-Content "$Src\version.txt" -TotalCount 1)".Trim()
$Log = Join-Path $env:TEMP "workplace-installation.log"
$Status = Join-Path $env:TEMP "workplace-installation-status.txt"

[xml]$x = @"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
 Width="760" Height="500" ResizeMode="CanMinimize" WindowStartupLocation="CenterScreen" Background="White" FontFamily="Segoe UI" FontSize="14" Foreground="#0F1B33" UseLayoutRounding="True">
 <Window.Resources>
  <LinearGradientBrush x:Key="Blue" StartPoint="0,0" EndPoint="1,0"><GradientStop Color="#0E7490" Offset="0"/><GradientStop Color="#3B5BDB" Offset="1"/></LinearGradientBrush>
  <Style TargetType="Button">
   <Setter Property="Padding" Value="18,9"/><Setter Property="Margin" Value="8,0,0,0"/><Setter Property="Foreground" Value="#2F4FD0"/><Setter Property="FontWeight" Value="SemiBold"/><Setter Property="Background" Value="White"/><Setter Property="BorderBrush" Value="#C9D6EA"/><Setter Property="Cursor" Value="Hand"/>
   <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" CornerRadius="9" BorderThickness="1" Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}" Padding="{TemplateBinding Padding}"><ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/></Border>
    <ControlTemplate.Triggers><Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="Opacity" Value="0.88"/></Trigger><Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#0F1B33"/></Trigger></ControlTemplate.Triggers>
   </ControlTemplate></Setter.Value></Setter>
  </Style>
 </Window.Resources>
 <Grid Background="White">
  <Grid.ColumnDefinitions><ColumnDefinition Width="210"/><ColumnDefinition/></Grid.ColumnDefinitions>
  <Border>
   <Border.Background><LinearGradientBrush StartPoint="0,0" EndPoint="1,1"><GradientStop Color="#DDF6FB" Offset="0"/><GradientStop Color="#F1EAFE" Offset="1"/></LinearGradientBrush></Border.Background>
   <DockPanel Margin="22,26">
    <StackPanel DockPanel.Dock="Top"><Image x:Name="Logo" Width="64" Height="64" HorizontalAlignment="Left"/><TextBlock Text="work/place" FontSize="22" FontWeight="Bold" Margin="0,12,0,0"/><TextBlock x:Name="Ver" Foreground="#55657F" FontSize="13" Margin="0,2,0,26"/>
     <TextBlock x:Name="S1" Margin="0,5"/><TextBlock x:Name="S2" Margin="0,5"/><TextBlock x:Name="S3" Margin="0,5"/></StackPanel>
    <TextBlock/>
   </DockPanel>
  </Border>
  <DockPanel Grid.Column="1" Margin="32,28,28,22">
   <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,14,0,0"><Button x:Name="Third"/><Button x:Name="Second"/><Button x:Name="First" Background="{StaticResource Blue}" Foreground="White" BorderBrush="#3B5BDB" IsDefault="True"/></StackPanel>
   <ScrollViewer VerticalScrollBarVisibility="Auto"><StackPanel>
    <TextBlock x:Name="Head" FontSize="24" FontWeight="Bold" TextWrapping="Wrap"/>
    <TextBlock x:Name="Body" TextWrapping="Wrap" LineHeight="22" Foreground="#33476B" Margin="0,12,0,0"/>
    <CheckBox x:Name="Autostart" IsChecked="True" Margin="0,18,0,0" FontSize="14"/>
    <StackPanel x:Name="Run" Margin="0,22,0,0">
     <ProgressBar x:Name="Bar" Height="12" Minimum="0" Maximum="100" Foreground="#3B5BDB" Background="#E6EDF7" BorderThickness="0"/>
     <TextBlock x:Name="Now" FontWeight="SemiBold" Margin="0,12,0,0" TextWrapping="Wrap"/>
     <TextBlock x:Name="Line" Foreground="#55657F" FontSize="12.5" Margin="0,4,0,0" TextTrimming="CharacterEllipsis"/>
    </StackPanel>
   </StackPanel></ScrollViewer>
  </DockPanel>
 </Grid>
</Window>
"@
$W = [Windows.Markup.XamlReader]::Load((New-Object Xml.XmlNodeReader $x))
$U = @{}; foreach ($n in "Logo", "Ver", "S1", "S2", "S3", "Third", "Second", "First", "Head", "Body", "Autostart", "Run", "Bar", "Now", "Line") { $U[$n] = $W.FindName($n) }
$W.Title = T "work/place installieren" "Install work/place"
$png = New-Object Windows.Media.Imaging.BitmapImage; $png.BeginInit(); $png.CacheOption = "OnLoad"; $png.UriSource = [Uri]"$Src\assets\icon.png"; $png.EndInit()
$U.Logo.Source = $png; $W.Icon = $png
$U.Ver.Text = "Version $Version"
$U.Autostart.Content = T "Mit Windows starten (empfohlen, damit Erinnerungen kommen)" "Start with Windows (recommended, so reminders work)"

$script:Page = ""; $script:Proc = $null; $script:Seen = 0; $script:Steps = 0; $script:Goal = 0; $script:InstallPython = $false; $script:Result = ""
function Btn($b, $text) { if ($text) { $b.Content = $text; $b.Visibility = "Visible" } else { $b.Visibility = "Collapsed" } }
function Show-Page($name, $detail = "") {
    $script:Page = $name; $s = 1
    $U.Autostart.Visibility = "Collapsed"; $U.Run.Visibility = "Collapsed"
    switch ($name) {
        "start" {
            if ($Update) {
                $U.Head.Text = T "work/place aktualisieren" "Update work/place"
                $U.Body.Text = T "work/place ist schon installiert. Ersetzt wird nur das Programm. Deine Notizen, Einstellungen und Sicherungen bleiben, wie sie sind.`n`nEin geöffnetes work/place wird dafür kurz beendet und danach neu gestartet." "work/place is already installed. Only the program is replaced. Your notes, settings and backups stay as they are.`n`nIf work/place is open, it is closed briefly and started again afterwards."
            } else {
                $U.Head.Text = T "Willkommen bei work/place" "Welcome to work/place"
                $U.Body.Text = T "Die Installation richtet alles ein, was work/place braucht, und legt Verknüpfungen im Startmenü und auf dem Desktop an.`n`n•  Administratorrechte sind nicht nötig.`n•  Beim ersten Mal dauert es einige Minuten, der Rechner muss mit dem Internet verbunden sein.`n•  Danach führt dich ein Assistent durch die Einrichtung." "Setup installs everything work/place needs and adds shortcuts to the Start menu and the desktop.`n`n•  Administrator rights are not required.`n•  The first installation takes a few minutes and needs an internet connection.`n•  Afterwards an assistant guides you through the settings."
                $U.Autostart.Visibility = "Visible"
            }
            Btn $U.First $(if ($Update) { T "Aktualisieren" "Update" } else { T "Installieren" "Install" }); Btn $U.Second (T "Abbrechen" "Cancel"); Btn $U.Third ""
        }
        "run" {
            $s = 2; $U.Head.Text = if ($Update) { T "work/place wird aktualisiert" "Updating work/place" } else { T "work/place wird installiert" "Installing work/place" }
            $U.Body.Text = T "Du kannst in der Zwischenzeit weiterarbeiten. Bitte schalte den Rechner nicht aus." "You can keep working in the meantime. Please do not switch off the computer."
            $U.Run.Visibility = "Visible"; Btn $U.First ""; Btn $U.Second ""; Btn $U.Third ""
        }
        "python" {
            $s = 2; $U.Head.Text = T "Python fehlt noch" "Python is missing"
            $U.Body.Text = T "work/place braucht Python, eine kostenlose Programmiersprache. Auf diesem Rechner ist keine passende Version (3.10 bis 3.13) installiert.`n`nSoll die Installation Python 3.12 jetzt für dich einrichten? Es kommt über den Paketdienst von Windows (winget), nur für dein Benutzerkonto." "work/place needs Python, a free programming language. No suitable version (3.10 to 3.13) is installed on this computer.`n`nShould setup install Python 3.12 for you now? It comes through the Windows package service (winget), for your user account only."
            Btn $U.First (T "Python installieren" "Install Python"); Btn $U.Second (T "Abbrechen" "Cancel"); Btn $U.Third (T "python.org öffnen" "Open python.org")
        }
        "error" {
            $s = 2; $U.Head.Text = T "Das hat nicht geklappt" "Something went wrong"
            $U.Body.Text = "$detail`n`n" + (T "Deine Notizen und Einstellungen sind unverändert. Das Protokoll zeigt, an welcher Stelle es nicht weiterging." "Your notes and settings are unchanged. The log shows where setup stopped.")
            Btn $U.First (T "Erneut versuchen" "Try again"); Btn $U.Second (T "Schließen" "Close"); Btn $U.Third (T "Protokoll öffnen" "Open log")
        }
        "done" {
            $s = 3; $U.Head.Text = if ($Update) { T "work/place ist aktuell" "work/place is up to date" } else { T "work/place ist installiert" "work/place is installed" }
            $U.Body.Text = if ($Update) { T "work/place startet gerade mit Version $Version." "work/place is starting with version $Version." }
                else { T "work/place öffnet sich in einem Moment. Ein Assistent führt dich dann durch die Einrichtung.`n`nDu findest work/place im Startmenü, auf dem Desktop und als Symbol unten rechts neben der Uhr.`n`nFür Vorbereitungen und Dokumente braucht work/place die KI Claude mit einem bezahlten Abo. Der Assistent hilft dir beim Verbinden." "work/place opens in a moment. An assistant then guides you through the settings.`n`nYou find work/place in the Start menu, on the desktop and as an icon at the bottom right next to the clock.`n`nFor preparations and documents work/place needs the AI Claude with a paid plan. The assistant helps you connect it." }
            Btn $U.First (T "Fertig" "Finish"); Btn $U.Second ""; Btn $U.Third ""
        }
    }
    $i = 0
    foreach ($t in (T "Willkommen" "Welcome"), (T "Installation" "Installation"), (T "Fertig" "Finished")) {
        $i++; $b = $U["S$i"]; $b.Text = $(if ($i -lt $s -or $name -eq "done") { "✓  " } else { "$i   " }) + $t
        $b.FontWeight = if ($i -eq $s) { "Bold" } else { "Normal" }; $b.Foreground = if ($i -le $s) { "#0F1B33" } else { "#55657F" }
    }
    if ($U.First.Visibility -eq "Visible") { [void]$U.First.Focus() }
    if ($Shots -and $W.IsLoaded) { Save-Shot $name }
}
function Save-Shot($name) {
    $W.UpdateLayout(); $r = $W.Content; $b = New-Object Windows.Media.Imaging.RenderTargetBitmap ([int]($r.ActualWidth * 2)), ([int]($r.ActualHeight * 2)), 192, 192, ([Windows.Media.PixelFormats]::Pbgra32)
    $b.Render($r); $e = New-Object Windows.Media.Imaging.PngBitmapEncoder; $e.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($b))
    $f = [IO.File]::Create((Join-Path $Shots "fenster-$name.png")); $e.Save($f); $f.Close()
}
# Dateien lesen, während install.ps1 noch hineinschreibt
function Read-Shared($path) {
    if (-not (Test-Path $path)) { return "" }
    $f = [IO.File]::Open($path, "Open", "Read", "ReadWrite"); try { (New-Object IO.StreamReader $f, ([Text.Encoding]::UTF8)).ReadToEnd() } finally { $f.Close() }
}
function Start-Run {
    Remove-Item $Status, $Log, "$Log.err" -ErrorAction SilentlyContinue
    $script:Seen = 0; $script:Steps = 0; $script:Goal = 4; $script:Result = ""; $script:Detail = ""; $U.Bar.Value = 0; $U.Now.Text = ""; $U.Line.Text = ""
    $a = "-NoProfile -ExecutionPolicy Bypass -File `"$Src\install.ps1`" -StatusFile `"$Status`""
    if ($script:InstallPython) { $a += " -InstallPython" }
    if (-not $U.Autostart.IsChecked) { $a += " -NoAutostart" }
    $script:Proc = Start-Process powershell.exe -ArgumentList $a -WindowStyle Hidden -PassThru -RedirectStandardOutput $Log -RedirectStandardError "$Log.err"
    $null = $script:Proc.Handle      # ohne diesen Zugriff kennt PowerShell 5.1 den Rückgabewert später nicht
    Show-Page "run"; $timer.Start()
}
function Read-Status {
    $rows = @((Read-Shared $Status) -split "`r?`n" | Where-Object { $_ })
    while ($script:Seen -lt $rows.Count) {
        $kind, $text = $rows[$script:Seen] -split "\|", 2; $script:Seen++
        if ($text -match " · ") { $text = ($text -split " · ", 2)[$(if ($German) { 0 } else { 1 })] }
        switch ($kind) {
            "step" { $script:Steps++; $U.Now.Text = $text; if ($U.Bar.Value -lt $script:Goal) { $U.Bar.Value = $script:Goal }
                     $script:Goal = @(6, 10, 18, 80, 84, 88, 95, 99)[[Math]::Min($script:Steps - 1, 7)] }
            "python" { $script:Result = "python" }
            "error" { $script:Result = "error"; $script:Detail = $text }
            "done" { $script:Result = "done" }
        }
    }
}
$timer = New-Object Windows.Threading.DispatcherTimer; $timer.Interval = [TimeSpan]::FromMilliseconds(400)
$timer.Add_Tick({
    try {
        $ended = $script:Proc.HasExited      # vor dem Lesen abfragen, sonst kann die letzte Zeile fehlen
        Read-Status
        # der Balken kriecht auf das Ziel des laufenden Schritts zu, damit man sieht, dass etwas passiert
        $U.Bar.Value += ($script:Goal - $U.Bar.Value) * 0.012
        $last = @((Read-Shared $Log) -split "[`r`n]+" | Where-Object { $_.Trim() -and $_ -notmatch "^==" }) | Select-Object -Last 1
        if ($last) { $U.Line.Text = "$last".Trim() }
        if ($Shots -and $script:Steps -ge 4 -and $U.Line.Text -match "Collecting|Downloading|Requirement" -and -not $script:ShotRun) { $script:ShotRun = $true; Save-Shot "laeuft" }
        if ($ended) {
            $timer.Stop()
            if ($script:Result -eq "done") { Show-Page "done"; if ($Auto) { $W.Close() } }
            elseif ($script:Result -eq "python" -and -not $Auto) { Show-Page "python" }
            else {
                $d = if ($script:Result -eq "error") { $script:Detail } else { "$(T 'Die Installation wurde unerwartet beendet.' 'Setup ended unexpectedly.') (Code $($script:Proc.ExitCode))" }
                Show-Page "error" $d; if ($Auto) { $script:Code = 1; $W.Close() }
            }
        }
    } catch { }      # Datei gerade gesperrt: beim nächsten Takt wieder
})
$U.First.Add_Click({
    switch ($script:Page) {
        "start" { Start-Run }
        "python" { $script:InstallPython = $true; Start-Run }
        "error" { Start-Run }
        "done" { $W.Close() }
    }
})
$U.Second.Add_Click({ $W.Close() })
$U.Third.Add_Click({ if ($script:Page -eq "python") { Start-Process "https://www.python.org/downloads/windows/" } elseif (Test-Path $Log) { Start-Process notepad.exe "`"$Log`"" } })
# Während der Installation bleibt das Fenster offen, ein halb kopiertes Programm hilft niemandem
$W.Add_Closing({ param($o, $e) if ($script:Page -eq "run" -and $script:Proc -and -not $script:Proc.HasExited) { $e.Cancel = $true; $U.Body.Text = T "Bitte warte, bis die Installation fertig ist. Du kannst das Fenster verkleinern." "Please wait until setup has finished. You can minimise the window." } })
$W.Add_ContentRendered({ if ($Auto) { if ($Shots) { Show-Page "python"; Show-Page "error" (T "Beispiel für eine Fehlermeldung." "Example of an error message."); Show-Page "start" }; Start-Run } })
Show-Page "start"
[void]$W.ShowDialog()
} catch {
    if ($Auto) { Write-Host "FEHLER: $_ $($_.ScriptStackTrace)"; exit 1 }
    # Fenster nicht möglich: Textfenster wie bisher
    Start-Process cmd.exe -ArgumentList "/c `"`"$Src\Installieren.cmd`" /text`""
}
exit $script:Code
