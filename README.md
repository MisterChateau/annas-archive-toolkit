# annas-archive-toolkit

Deux petits scripts pour **chercher** et **télécharger** des livres depuis
Library Genesis — sans navigateur, sans captcha, et en contournant les blocages
habituels (DNS filtré par le FAI, machines à sous/redirecteurs).

- `anna_search.py` — cherche par auteur ou titre et renvoie les `md5`
- `anna_download.py` — télécharge un `md5` depuis les miroirs LibGen (et peut pousser vers Google Drive)

> ⚠️ **Changement de contexte (déc. 2026)** : Anna's Archive a fermé après une
> action coercitive (« locked out of our servers »). L'API membre
> `fast_download.json` n'existe plus. Les scripts passent désormais **uniquement
> par LibGen** : le `md5` LibGen est identique à l'ancien `md5` Anna's Archive.

100 % bibliothèque standard Python (3.8+), aucune dépendance à installer.
`curl` est utilisé en interne.

---

## Comment ça marche

| Problème | Solution |
|---|---|
| Les domaines `libgen.is` / `libgen.rs` ne résolvent plus (blocage FAI) | miroirs **libgen.li** (`.bz`, `.gl`, `.la`), résolus via **DNS-over-HTTPS** puis `curl --resolve` |
| Téléchargement direct bloqué / liens changeants | page `ads.php?md5=…` → lien temporaire `get.php?md5=…&key=…` → redirection vers un CDN (Cloudflare) |

Flux : `anna_search.py` (LibGen) → `md5` → `anna_download.py` (LibGen `ads.php` → CDN).

---

## Installation

```bash
git clone https://github.com/<toi>/annas-archive-toolkit.git
cd annas-archive-toolkit
chmod +x anna_search.py anna_download.py
```

---

## Chercher

```bash
# par auteur
./anna_search.py author "Chapoutot"

# filtrer les homonymes (indispensable : il y a des « Chapoutot » en cardiologie…)
./anna_search.py author "Chapoutot" --author-match "Johann"

# par titre
./anna_search.py title "Libres d'obéir"

# ne garder que certains formats
./anna_search.py author "Graeber" --author-match "David" --ext epub

# sortie JSON (pour scripter)
./anna_search.py author "Graeber" --json > graeber.json

# juste les md5, un par ligne
./anna_search.py author "Graeber" --author-match "David" > md5s.txt
```

Sortie typique :

```
# 127 fichiers sur libgen.bz pour 'Chapoutot'
2007 pdf   5d69e685339ae33248f3e2bcb335c046 L'archéologie nazie | Johann Chapoutot
```

Options : `--author-match REGEX`, `--filter REGEX`, `--ext epub,pdf`, `--limit N`, `--json`.

---

## Télécharger

```bash
# dans le dossier courant
./anna_download.py c96930f4a9a002e1466def886bc8323b

# dans un dossier précis
./anna_download.py -o ~/livres c96930f4a9a002e1466def886bc8323b

# on peut coller une URL complète, le md5 est extrait
./anna_download.py https://annas-archive.gl/md5/c96930f4…

# upload Google Drive (nécessite la CLI gog : https://github.com/steipete/gog)
./anna_download.py c96930f4… --drive <FOLDER_ID> --account moi@gmail.com
```

Le script parcourt les miroirs (`libgen.bz` → `.gl` → `.la`) jusqu'à en trouver
un joignable et qui possède le fichier ; le nom de fichier vient de l'en-tête
`Content-Disposition` (nettoyé/tronqué pour ext4).

### Tout télécharger d'un auteur

```bash
./anna_search.py author "Norman Ajari" --json \
  | python3 -c "import sys,json;[print(b['md5']) for b in json.load(sys.stdin)]" \
  | while read md5; do ./anna_download.py "$md5" -o ~/livres; sleep 2; done
```

---

## Limites connues

- **Plus de quota Anna's Archive** : l'API membre est morte (en pratique, plus besoin de clé ni d'abonnement).
- **Couverture** : on ne trouve que ce qui est indexé par LibGen. Un livre très
  récent, un auto-édition ou un texte jamais scanné restera introuvable.
- **Fichiers fantômes** : certains `md5` existent en base mais le fichier a été
  retiré des miroirs → échec sur tous les domaines.
- **Pas de pagination** sur les miroirs : la recherche renvoie d'un coup tous les
  identifiants de fichiers correspondants (parfois plusieurs centaines).
- **Langue** : LibGen n'expose pas la langue dans son JSON d'édition — filtrez
  sur le titre ou l'éditeur.

---

## Dépannage

| Symptôme | Cause / solution |
|---|---|
| Aucun miroir LibGen joignable | le FAI bloque aussi le DoH ; changer de réseau ou passer par un VPN |
| « le serveur a renvoyé une page HTML » | lien `get.php` expiré ou miroir en carafe → le script essaie le suivant |
| `md5 invalide` | vérifiez qu'il fait bien 32 caractères hexadécimaux |
| Nom de fichier trop long | corrigé : le nom est tronqué à 200 octets |

---

## Note légale

Ces scripts ne font qu'automatiser des requêtes vers des services tiers.
Le téléchargement d'œuvres protégées n'est légal que dans le cadre prévu par
la loi de ton pays (copie privée, exception pédagogique, œuvres libres…).
À utiliser en connaissance de cause, sous ta responsabilité.

## Licence

MIT — voir [LICENSE](LICENSE).
