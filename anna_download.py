#!/usr/bin/env python3
"""Téléchargement de fichiers depuis les miroirs LibGen (sans Anna's Archive).

Depuis la fermeture d'Anna's Archive (déc. 2026), l'API membre fast_download
est hors service. Ce script passe par les miroirs LibGen (libgen.li / .bz /
.gl / .la) : page `ads.php?md5=…` → lien temporaire `get.php` → CDN.

La résolution DNS passe par DoH (Cloudflare) et l'IP est forcée avec
`curl --resolve` (les FAI bloquent souvent libgen.is/.rs).

Usage :
  anna_download.py <md5|url> [--output DIR] [--drive FOLDER_ID] [--account EMAIL]

Exemples :
  anna_download.py f3d7b9c54d3b521e7de2afd13e62baed
  anna_download.py -o ~/livres f3d7b9c54d3b521e7de2afd13e62baed
  anna_download.py https://annas-archive.gl/md5/f3d7b9c5…
  anna_download.py <md5> --drive 1AbC... --account moi@gmail.com
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anna_search import MIRRORS, UA, pick_mirror_for, curl  # noqa: E402

MAX_NAME_BYTES = 200  # ext4 : 255 octets max par nom de fichier


def safe_filename(name):
    name = re.sub(r'[<>:"/\\|?*\r\n]', "_", name).strip()
    if len(name.encode("utf-8")) <= MAX_NAME_BYTES:
        return name
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    tail = ("." + ext) if ext else ""
    keep = MAX_NAME_BYTES - len(tail.encode("utf-8"))
    return stem.encode("utf-8")[-keep:].decode("utf-8", "ignore").lstrip(" _-") + tail


def filename_from_headers(headers):
    """Content-Disposition: attachment; filename="..."; charset=UTF-8"""
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";\r\n]+)"?', headers, re.I)
    if not m:
        return None
    return urllib.parse.unquote(m.group(1))


def download_via_libgen(md5, out_dir, host, ip):
    """ads.php -> get.php -> CDN. Retourne le chemin final ou None."""
    page = curl(f"https://{host}/ads.php?md5={md5}", host, ip)
    link = re.search(r'href="(get\.php\?[^"]+)"', page)
    if not link:
        print(f"   ⚠️  {host} : pas de lien get.php (fichier absent du miroir ?)")
        return None
    url = f"https://{host}/{link.group(1)}"

    tmp = out_dir / f".{md5}.part"
    headers_file = out_dir / f".{md5}.headers"
    print(f"📥 {host} → CDN…")
    r = subprocess.run(
        ["curl", "-sSL", "-m", "600", "--resolve", f"{host}:443:{ip}", "-A", UA,
         "-D", str(headers_file), "-o", str(tmp), url],
        capture_output=True, text=True)
    headers = headers_file.read_text(errors="replace") if headers_file.exists() else ""
    headers_file.unlink(missing_ok=True)
    if r.returncode != 0:
        print(f"   ⚠️  curl : {r.stderr.strip()[-200:]}")
        tmp.unlink(missing_ok=True)
        return None
    if not tmp.exists() or tmp.stat().st_size == 0:
        print(f"   ⚠️  fichier vide")
        tmp.unlink(missing_ok=True)
        return None

    ctype = ""
    # -L peut produire plusieurs blocs d'en-têtes (307 puis 200) : on garde le dernier
    blocks = re.split(r"\r?\n\r?\n", headers)
    last = next((b for b in reversed(blocks) if b.strip().upper().startswith("HTTP/")), headers)
    m = re.search(r"^content-type:\s*(.+)$", last, re.I | re.M)
    if m:
        ctype = m.group(1).strip().lower()
    if "text/html" in ctype:
        print("   ⚠️  le serveur a renvoyé une page HTML (lien expiré / quota)")
        tmp.unlink(missing_ok=True)
        return None

    name = filename_from_headers(last)
    if not name:
        name = f"{md5}.{ 'epub' if 'epub' in ctype else 'pdf' }"
    out = out_dir / safe_filename(name)
    tmp.replace(out)
    print(f"✅ {out.stat().st_size / 1024 / 1024:.1f} MB → {out}")
    return str(out)


def download_book(md5, output_dir=None):
    out_dir = Path(output_dir) if output_dir else Path.cwd()
    out_dir.mkdir(parents=True, exist_ok=True)
    tried = set()
    for _ in range(len(MIRRORS)):
        host, ip = pick_mirror_for(tried)
        tried.add(host)
        if not host:
            break
        print(f"📡 Miroir {host} ({ip})…")
        path = download_via_libgen(md5, out_dir, host, ip)
        if path:
            return path
    print("❌ Échec sur tous les miroirs (fichier retiré, miroir bloqué, ou md5 inconnu).")
    return None


def upload_drive(filepath, folder_id, account=None):
    """Upload via la CLI gog (Google Workspace). Optionnel."""
    gog = shutil.which("gog")
    if not gog:
        print("⚠️  CLI 'gog' introuvable — upload Drive ignoré.")
        return False
    cmd = [gog, "drive", "upload", filepath, "--parent", folder_id]
    if account:
        cmd += ["--account", account]
    print("☁️  Upload Google Drive…")
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0:
        print("✅ Uploadé")
        for line in out.splitlines():
            if "drive.google.com" in line:
                print(f"🔗 {line.strip()}")
        return True
    print(f"⚠️  Échec upload : {out[-300:]}")
    return False


def main():
    ap = argparse.ArgumentParser(description="Télécharger un fichier (miroirs LibGen)")
    ap.add_argument("md5", help="md5 ou URL /md5/…")
    ap.add_argument("-o", "--output", help="Dossier de sortie")
    ap.add_argument("--drive", metavar="FOLDER_ID", help="Uploader vers ce dossier Google Drive")
    ap.add_argument("--account", help="Compte Google (pour gog)")
    a = ap.parse_args()

    md5 = a.md5
    m = re.search(r"/md5/([a-f0-9]{32})", md5)
    if m:
        md5 = m.group(1)
        print(f"📌 md5 extrait : {md5}")
    if not re.fullmatch(r"[a-f0-9]{32}", md5):
        sys.exit(f"❌ md5 invalide : {md5}")

    path = download_book(md5, a.output)
    if path and a.drive:
        upload_drive(path, a.drive, a.account)
    elif path:
        print("💡 Pour uploader : --drive <FOLDER_ID> --account toi@gmail.com")


if __name__ == "__main__":
    main()
