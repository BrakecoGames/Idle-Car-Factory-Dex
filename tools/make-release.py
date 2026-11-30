# Car Factory Tycoon — © 2026 Brakeco Games. All rights reserved.
"""Maakt de releasemap volgens de Brakeco-mapstructuur.

Gebruik:
  python3 tools/make-release.py --out <map> [--version 1.1.0] [--date YYYY-MM-DD]
         [--win-root "C:\\Users\\Remco\\iCloudDrive\\Brakeco Games\\04. Carfactory Dex"]
         [--shots <map met screenshots>] [--testreport <bestand>] [--sim <bestand>]

Resultaat in <map>/<gamemap>/:
  .claude/                 werkafspraken voor Claude (CLAUDE.md)
  01. Afbeeldingen/        icoon, covers en screenshots van de actuele versie
  02. Broncode/            bewerkbare broncode van de actuele versie
  03. Bronmateriaal/       ontwerpmateriaal (speldata-overzicht, balans) + uitleg
  Car Factory Tycoon versie <datum> v<versie>/   startbare versie, pakketten, broncode, documentatie
  Car Factory Tycoon spelen.lnk                  snelkoppeling naar de launcher van deze release
Bestaande versiemappen worden nooit aangeraakt.
"""
import argparse, datetime, io, os, pathlib, re, shutil, subprocess, sys, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
TITLE = 'Car Factory Tycoon'
GAME_DIR = '04. Carfactory Dex'
GAME_FILES = ['index.html', 'css', 'js', 'assets']  # wat het spel nodig heeft om te draaien


def crlf(text):
    return text.replace('\r\n', '\n').replace('\n', '\r\n')


def write(path, text, windows=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((crlf(text) if windows else text).encode('utf-8'))


def git_files():
    out = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [f for f in out.splitlines() if f]


def copy_game(dst):
    for name in GAME_FILES:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dst / name)
        else:
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst / name)


LAUNCHER_PS1 = r'''# Car Factory Tycoon - lokale launcher (c) 2026 Brakeco Games
# Start een kleine webserver voor de map 'spel' en opent het spel in de standaardbrowser.
# Je voortgang wordt per adres opgeslagen; daarom gebruikt de launcher altijd eerst poort 8765.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\spel')).Path
$types = @{ '.html' = 'text/html; charset=utf-8'; '.js' = 'text/javascript; charset=utf-8'; '.css' = 'text/css; charset=utf-8';
            '.png' = 'image/png'; '.jpg' = 'image/jpeg'; '.ico' = 'image/x-icon'; '.svg' = 'image/svg+xml'; '.json' = 'application/json' }
$listener = $null; $port = 0
foreach ($p in 8765..8785) {
  $l = New-Object System.Net.HttpListener
  $l.Prefixes.Add("http://localhost:$p/")
  try { $l.Start(); $listener = $l; $port = $p; break } catch { $l.Close() }
}
if (-not $listener) { Write-Host 'Geen vrije poort gevonden (8765-8785).'; Read-Host 'Druk op Enter om te sluiten'; exit 1 }
$url = "http://localhost:$port/index.html"
$Host.UI.RawUI.WindowTitle = 'Car Factory Tycoon - server'
Write-Host ''
Write-Host "  Car Factory Tycoon draait op $url"
if ($port -ne 8765) { Write-Host '  Let op: andere poort dan normaal, dus een aparte opslag.' }
Write-Host '  Sluit dit venster om het spel te stoppen.'
Write-Host ''
Start-Process $url
while ($listener.IsListening) {
  $ctx = $listener.GetContext()
  try {
    $rel = [Uri]::UnescapeDataString($ctx.Request.Url.AbsolutePath.TrimStart('/'))
    if ($rel -eq '') { $rel = 'index.html' }
    $file = [IO.Path]::GetFullPath((Join-Path $root $rel))
    if (-not $file.StartsWith($root, [StringComparison]::OrdinalIgnoreCase) -or -not (Test-Path -LiteralPath $file -PathType Leaf)) {
      $ctx.Response.StatusCode = 404
    } else {
      $bytes = [IO.File]::ReadAllBytes($file)
      $ct = $types[[IO.Path]::GetExtension($file).ToLower()]
      if (-not $ct) { $ct = 'application/octet-stream' }
      $ctx.Response.ContentType = $ct
      $ctx.Response.Headers.Add('Cache-Control', 'no-cache')
      $ctx.Response.ContentLength64 = $bytes.Length
      $ctx.Response.OutputStream.Write($bytes, 0, $bytes.Length)
    }
  } catch { } finally { $ctx.Response.Close() }
}
'''

LAUNCHER_BAT = r'''@echo off
rem Car Factory Tycoon - start het spel via de lokale launcher (c) 2026 Brakeco Games
title Car Factory Tycoon
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0launcher\start-server.ps1"
if errorlevel 1 (
  echo.
  echo De lokale server kon niet starten. De offline versie wordt geopend.
  start "" "%~dp0{offline}"
  timeout /t 5 >nul
)
'''


def data_overview():
    """Speldata (stations, modellen, upgrades, technologie, merk-mijlpalen) als Markdown-tabellen."""
    js = r'''
const fs=require('fs'),vm=require('vm');vm.runInThisContext(fs.readFileSync(process.argv[1],'utf8'));
const f=CFT.fmtMoney,o=[];
o.push('## Productiestations\n\n| # | Station | Waarde × | Basistijd | Bouwkosten | Bouwtijd | Upgrade basis | Groei |\n|---|---|---|---|---|---|---|---|');
CFT.STATIONS.forEach((s,i)=>o.push(`| ${i+1} | ${s.icon} ${s.name} | ${s.stage} | ${s.time}s | ${f(s.build)} | ${s.buildTime}s | ${f(s.upBase)} | ${s.upGrowth} |`));
o.push('\nMijlpalen (×2 snelheid): '+CFT.MILESTONES.join(', '));
o.push('\n## Automodellen\n\n| Model | Categorie | Prijs | Kosten | Bouwtijd × | Ontwikkeling | Vereiste |\n|---|---|---|---|---|---|---|');
CFT.MODELS.forEach(m=>o.push(`| ${m.name} | ${m.cat} | ${f(m.price)} | ${f(m.cost)} | ${m.tm} | ${f(m.research)} | ${m.req?JSON.stringify(m.req):'-'} |`));
o.push('\n## Bedrijfsupgrades\n\n| Upgrade | Basis | Groei | Max |\n|---|---|---|---|');
CFT.UPGRADES.forEach(u=>o.push(`| ${u.icon} ${u.name} | ${f(u.base)} | ${u.growth} | ${u.max} |`));
o.push('\n## Technologie\n\n| Technologie | Kosten | Vereiste | Effect |\n|---|---|---|---|');
CFT.TECH.forEach(t=>o.push(`| ${t.icon} ${t.name} | ${f(t.cost)} | ${JSON.stringify(t.req)} | ${t.desc} |`));
o.push('\n## Productielijnen\n\n| Lijn | Kosten | Bouwtijd | Vereiste |\n|---|---|---|---|');
CFT.LINE_COST.forEach((c,i)=>o.push(`| ${i+1} | ${f(c)} | ${CFT.LINE_TIME[i]}s | ${CFT.LINE_REQ[i]?JSON.stringify(CFT.LINE_REQ[i]):'-'} |`));
o.push('\n## Merk-mijlpalen (prestige)\n\nSterren per herstart: ⌊√(verdiend deze run / $1B)⌋, elke ster +10% inkomsten.\n\n| Sterren | Voordeel |\n|---|---|');
CFT.BRAND_PERKS.forEach(p=>o.push(`| ${p.stars} | ${p.icon} ${p.text} |`));
o.push('\n## Prestaties ('+CFT.ACHIEVEMENTS.length+', elk +3% inkomsten)\n\n| Prestatie | Voorwaarde |\n|---|---|');
CFT.ACHIEVEMENTS.forEach(a=>o.push(`| ${a.icon} ${a.name} | ${a.desc} |`));
console.log(o.join('\n'));'''
    return subprocess.run(['node', '-e', js, str(ROOT / 'js' / 'data.js')], capture_output=True, text=True, check=True).stdout


def make_ico(png, ico):
    from PIL import Image
    Image.open(png).convert('RGBA').save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def make_lnk(path, target, work_dir, icon, description):
    import pylnk3
    pylnk3.for_file(target, str(path), description=description, icon_file=icon, work_dir=work_dir)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--version', required=True)
    ap.add_argument('--date', default=None)
    ap.add_argument('--win-root', default=r'C:\Users\Remco\iCloudDrive\Brakeco Games' + '\\' + GAME_DIR)
    ap.add_argument('--shots', default=None)
    ap.add_argument('--testreport', default=None)
    ap.add_argument('--sim', default=None)
    a = ap.parse_args()

    if a.date is None:
        from zoneinfo import ZoneInfo
        a.date = datetime.datetime.now(ZoneInfo('Europe/Amsterdam')).strftime('%Y-%m-%d')
    rel_name = f'{TITLE} versie {a.date} v{a.version}'
    game = pathlib.Path(a.out) / GAME_DIR
    rel = game / rel_name
    if rel.exists():
        sys.exit(f'Versiemap bestaat al, niets overschreven: {rel}')
    commit = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()

    # bundels bouwen
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build-single.py')], check=True, capture_output=True)
    single = ROOT / 'dist' / 'car-factory-tycoon.html'
    offline_name = f'{TITLE} (offline, 1 bestand).html'

    # ---------- vaste mappen (actuele versie) ----------
    for d in ['.claude', '01. Afbeeldingen', '02. Broncode', '03. Bronmateriaal']:
        (game / d).mkdir(parents=True, exist_ok=True)
    # 01. Afbeeldingen: vervangen door de actuele set
    img = game / '01. Afbeeldingen'
    shutil.rmtree(img); img.mkdir()
    for p in sorted((ROOT / 'assets').glob('*.png')):
        shutil.copy2(p, img / p.name)
    if a.shots:
        (img / 'Screenshots').mkdir()
        for p in sorted(pathlib.Path(a.shots).glob('*.png')):
            shutil.copy2(p, img / 'Screenshots' / p.name)
    # 02. Broncode: vervangen door de broncode van deze versie
    src = game / '02. Broncode'
    shutil.rmtree(src); src.mkdir()
    for f in git_files():
        (src / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, src / f)
    # 03. Bronmateriaal
    bm = game / '03. Bronmateriaal'
    write(bm / 'Speldata-overzicht.md', f'# {TITLE} — speldata v{a.version}\n\nAutomatisch gegenereerd uit `js/data.js` ({a.date}, commit {commit}).\n\n' + data_overview())
    if a.sim:
        write(bm / 'Balanssimulatie 30 min.txt', pathlib.Path(a.sim).read_text(encoding='utf-8'))
    write(bm / 'LEESMIJ.md', f'''# Bronmateriaal — {TITLE}

Deze map bevat het ontwerpmateriaal van de actuele versie (v{a.version}).

- `Speldata-overzicht.md` — alle stations, modellen, upgrades, technologie, lijnen, merk-mijlpalen en prestaties met hun waarden (gegenereerd uit `js/data.js`).
- `Balanssimulatie 30 min.txt` — uitvoer van `node tools/simulate.js 30`: wanneer alles vrijkomt.

**Let op:** de game bevat geen aparte ontwerpbestanden (zoals .psd, .ai of .blend). Alle 3D-modellen, geluiden en muziek
worden in de code zelf opgebouwd (three.js en WebAudio), en de covers en het icoon staan als eindbestanden in
`01. Afbeeldingen`. Als er oorspronkelijke ontwerpbestanden van de covers bestaan, horen ze in deze map.
''')
    write(game / '.claude' / 'CLAUDE.md', f'''# {TITLE} (Carfactory Dex) — werkafspraken

## Mapstructuur
- `01. Afbeeldingen` — icoon, covers (1920×1080, 800×1200, 800×800) en screenshots van de **actuele** versie.
- `02. Broncode` — bewerkbare broncode van de **actuele** versie (zelfde inhoud als de Git-repository).
- `03. Bronmateriaal` — ontwerpmateriaal (speldata, balans); oorspronkelijke ontwerpbestanden horen hier.
- `{TITLE} versie YYYY-MM-DD vX.Y.Z` — één map per release (datum in Europe/Amsterdam). Bevat een startbare
  versie, distributiepakketten, de broncode en documentatie van die release. **Eerdere versiemappen nooit wijzigen of verwijderen.**
- `{TITLE} spelen.lnk` — snelkoppeling naar de launcher van de nieuwste release (lokaal adres → eerst launcher).

## Nieuwe release maken
In de Git-repository (Brakeco Games / Idle-Car-Factory-Dex):
```
python3 -m http.server 8123 &
node tools/playtest.js            # moet volledig slagen
python3 tools/make-release.py --out <tijdelijke map> --version X.Y.Z
```
Verhoog ook `CFT.VERSION` in `js/data.js`. Kopieer daarna de inhoud van `<tijdelijke map>/{GAME_DIR}` naar deze map.

## Laatste release
v{a.version} — {a.date} — commit {commit}
''')

    # ---------- versiemap ----------
    rel.mkdir(parents=True)
    copy_game(rel / 'spel')
    write(rel / 'launcher' / 'start-server.ps1', LAUNCHER_PS1, windows=True)
    write(rel / 'Spel starten.bat', LAUNCHER_BAT.replace('{offline}', offline_name), windows=True)
    shutil.copy2(single, rel / offline_name)
    # distributiepakketten
    dist = rel / 'Distributie'
    dist.mkdir()
    with zipfile.ZipFile(dist / f'car-factory-tycoon-crazygames-v{a.version}.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / 'index.html', 'index.html')
        for d in ['css', 'js']:
            for p in sorted((ROOT / d).rglob('*')):
                if p.is_file():
                    z.write(p, str(p.relative_to(ROOT)).replace(os.sep, '/'))
        z.write(ROOT / 'assets' / 'icon.png', 'assets/icon.png')
    shutil.copy2(single, dist / f'car-factory-tycoon-v{a.version}.html')
    (dist / 'Thumbnails CrazyGames').mkdir()
    for p in sorted((ROOT / 'assets').glob('cover-*.png')):
        shutil.copy2(p, dist / 'Thumbnails CrazyGames' / p.name)
    # broncode van deze release
    (rel / 'Broncode').mkdir()
    subprocess.run(['git', 'archive', '--format=zip', f'--prefix=car-factory-tycoon-v{a.version}/', '-o',
                    str(rel / 'Broncode' / f'car-factory-tycoon-broncode-v{a.version}.zip'), 'HEAD'], cwd=ROOT, check=True)
    # documentatie
    doc = rel / 'Documentatie'
    doc.mkdir()
    for f in ['README.md', 'GAME_IMPROVEMENT_LOG.md', 'LICENSE.txt']:
        shutil.copy2(ROOT / f, doc / f)
    if a.testreport:
        write(doc / 'Testrapport.txt', pathlib.Path(a.testreport).read_text(encoding='utf-8'))
    notes = ROOT / 'RELEASE_NOTES.md'
    if notes.exists():
        shutil.copy2(notes, doc / 'RELEASE_NOTES.md')

    # ---------- snelkoppelingen (lokaal adres → eerst de launcher) ----------
    ico = rel / 'launcher' / 'car-factory-tycoon.ico'
    make_ico(ROOT / 'assets' / 'icon.png', ico)
    win_rel = a.win_root + '\\' + rel_name
    target = win_rel + '\\Spel starten.bat'
    icon = win_rel + '\\launcher\\car-factory-tycoon.ico'
    desc = f'{TITLE} v{a.version} - start de lokale launcher en opent het spel'
    make_lnk(rel / f'{TITLE} spelen.lnk', target, win_rel, icon, desc)
    make_lnk(game / f'{TITLE} spelen.lnk', target, win_rel, icon, desc)
    write(rel / 'LEESMIJ.txt', f'''{TITLE} v{a.version} ({a.date})
(c) 2026 Brakeco Games

SPELEN
  - Dubbelklik "{TITLE} spelen" (snelkoppeling) of "Spel starten.bat".
    De launcher start een lokale server op http://localhost:8765 en opent het spel in je browser.
    Sluit het zwarte servervenster om te stoppen.
  - Zonder launcher: open "{offline_name}" (werkt direct, ook offline).
    Let op: deze versie heeft een eigen opslag, los van de launcher-versie.

INHOUD
  spel\\                    het spel (index.html, css, js, assets)
  launcher\\                lokale webserver (PowerShell) en icoon
  Distributie\\             upload voor CrazyGames (zip), los HTML-bestand, thumbnails
  Broncode\\                broncode van deze release (zip, commit {commit})
  Documentatie\\            README, release notes, verbeterlogboek, testrapport, licentie

De snelkoppelingen verwijzen naar:
  {target}
''', windows=True)
    print('ok', rel)


if __name__ == '__main__':
    main()
