"""Vorlagen für contacts-4.js: alt (Vault mit Nummern-Ordnern), leer (dasselbe ohne Projekte), ohnedb (work/place-Ordner ohne Datenbank mit einer fehlerhaften Datei).

   python werkzeuge/tests/fields/contacts-setup.py <ordner>
   python werkzeuge/tests/teststand.py <arbeitsordner> --port 8801 --vorlage <ordner>/alt
"""
import json, shutil, subprocess, sys, pathlib as P, datetime as dt
C = P.Path(__file__).resolve().parents[3]; OUT = P.Path(sys.argv[1]); T = dt.date.today().isoformat()
def base(n):
    r = OUT / n; shutil.rmtree(r, ignore_errors=True); (r / "data").mkdir(parents=True)
    (r / "data/config.json").write_text(json.dumps({"vault_name": "Beispiel", "self_names": ["Alex Beispiel"], "app": {"user_name": "Alex Beispiel"}})); return r / "vault"
def w(v, rel, t): f = v / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(t, encoding="utf-8")
for n in ("alt", "leer"):
    v = base(n); shutil.copytree(C / "vorlagen/Vault", v); (v / "01 Daily Notes").mkdir(exist_ok=True); (v / "03 Projekte").mkdir(exist_ok=True)
    if n == "alt":
        w(v, "00 Cockpit/Institutionen.md", "# Institutionen\n\n## Institutionen\n\n| Kürzel | Name | Typ | Projekte |\n| --- | --- | --- | --- |\n| MUS | Stadt Musterstadt | kommune | Datenplattform |\n\n## Personen\n\n| Person | Kürzel | Funktion | Rollen |\n| --- | --- | --- | --- |\n| Erika Musterfrau | MUS |  |  |\n| Anna Weber | MUS | Leitung |  |\n")
        w(v, "03 Projekte/Stadt Musterstadt/Datenplattform/Datenplattform.md", "---\nstatus: aktiv\nkunde: Stadt Musterstadt\nkontakte: [Erika Musterfrau]\n---\n\n# Datenplattform\n\n- [ ] Konzept prüfen\n")
        w(v, "01 Daily Notes/%s.md" % T, "---\nkontakte: [Noah Neu, Anna Weber]\n---\n\n# %s\n\n## [[03 Projekte/Stadt Musterstadt/Datenplattform/Datenplattform|Datenplattform]]\n\nKontakte: Noah Neu, Anna Weber\n\nGespräch mit [[Noah Neu]] zum Plan.\n" % T)
v = base("ohnedb"); subprocess.run([sys.executable, str(C / "werkzeuge/workplace_demo.py"), str(v)], check=True, stdout=subprocess.DEVNULL)
for f in (v / "System").glob("kern.db*"): f.unlink()
w(v, "Personen/Einname.md", "---\ntyp: person\n---\n\n# Einname\n")
