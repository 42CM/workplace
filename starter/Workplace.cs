// Workplace.exe: kleiner Starter mit eigenem Symbol und Namen.
// Startet die App (pythonw.exe aus .venv mit app.py) und bleibt so lange offen, wie sie läuft.
// Dadurch steht im Task-Manager „Workplace“ mit dem Logo, die Python-Prozesse hängen darunter.
// install.ps1 übersetzt diese Datei mit dem csc.exe aus dem .NET Framework, das jedes Windows 10/11 mitbringt.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("Workplace")]
[assembly: AssemblyProduct("Workplace")]
[assembly: AssemblyDescription("Workplace")]
[assembly: AssemblyVersion("2.0.0.0")]

static class Starter {
    static string Quote(string a) {
        if (a.Length > 0 && a.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return a;
        return "\"" + a.Replace("\"", "\\\"") + "\"";
    }

    [STAThread]
    static int Main(string[] args) {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string py = Path.Combine(dir, ".venv", "Scripts", "pythonw.exe");
        string app = Path.Combine(dir, "app.py");
        if (!File.Exists(py) || !File.Exists(app)) {
            System.Windows.Forms.MessageBox.Show("Workplace ist nicht vollständig installiert. Bitte Installieren.cmd ausführen.\n\nWorkplace is not fully installed. Please run Installieren.cmd.", "Workplace");
            return 1;
        }
        var sb = new StringBuilder(Quote(app));
        foreach (var a in args) sb.Append(' ').Append(Quote(a));
        var psi = new ProcessStartInfo(py, sb.ToString()) { WorkingDirectory = dir, UseShellExecute = false };
        using (var p = Process.Start(psi)) {
            p.WaitForExit();
            return p.ExitCode;
        }
    }
}
