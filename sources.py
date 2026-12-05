"""Collecte des offres de stage.

Sources prises en charge :
  - France Travail (API officielle « Offres d'emploi v2 », gratuite : francetravail.io)
  - Adzuna (API officielle, agrège de nombreux sites d'emploi : developer.adzuna.com)
  - Liens collés dans offres/liens.txt (lecture de la page + données JobPosting si présentes)
  - Fichiers texte déposés dans offres/*.txt (copier-coller d'une annonce Indeed, LinkedIn…)

Indeed et LinkedIn interdisent l'aspiration automatique de leurs pages : pour ces sites,
colle le lien ou le texte de l'annonce, l'agent fait le reste.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import requests

UA = {"User-Agent": "Mozilla/5.0 (stage-agent; usage personnel)"}
TIMEOUT = 20


def make_id(*parts: str) -> str:
    raw = "|".join((p or "").strip().lower() for p in parts)
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def offre(titre, entreprise, ville, description, url="", source="", date="", contrat="") -> dict:
    return {
        "id": make_id(titre, entreprise, ville) if (titre or entreprise) else make_id(url or description[:200]),
        "titre": (titre or "").strip(),
        "entreprise": (entreprise or "").strip(),
        "ville": (ville or "").strip(),
        "description": re.sub(r"\s+\n", "\n", (description or "").strip()),
        "url": url or "",
        "source": source,
        "date": date or "",
        "contrat": contrat or "",
    }


# ---------------------------------------------------------------- France Travail
FT_TOKEN_URL = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire"
FT_SEARCH_URL = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"


def france_travail(mots_cles: list[str], departements: list[str]) -> list[dict]:
    cid, secret = os.getenv("FT_CLIENT_ID"), os.getenv("FT_CLIENT_SECRET")
    if not (cid and secret):
        return []
    tok = requests.post(FT_TOKEN_URL, timeout=TIMEOUT, data={
        "grant_type": "client_credentials", "client_id": cid, "client_secret": secret,
        "scope": "api_offresdemploiv2 o2dsoffre"}).json()["access_token"]
    out = []
    for mc in mots_cles:
        for dep in departements:
            r = requests.get(FT_SEARCH_URL, timeout=TIMEOUT, headers={"Authorization": f"Bearer {tok}"},
                             params={"motsCles": mc, "departement": dep, "range": "0-149"})
            if r.status_code not in (200, 206):
                continue
            for o in r.json().get("resultats", []):
                lieu = o.get("lieuTravail") or {}
                of = offre(
                    o.get("intitule"), (o.get("entreprise") or {}).get("nom", ""),
                    lieu.get("libelle", ""), o.get("description", ""),
                    (o.get("origineOffre") or {}).get("urlOrigine", ""), "France Travail",
                    o.get("dateCreation", "")[:10], o.get("typeContratLibelle", ""))
                if lieu.get("latitude") and lieu.get("longitude"):
                    of["coords"] = {"lat": float(lieu["latitude"]), "lon": float(lieu["longitude"])}
                out.append(of)
    return out


# ---------------------------------------------------------------- Adzuna
def adzuna(mots_cles: list[str], villes: list[str], distance_km: int = 25) -> list[dict]:
    aid, key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if not (aid and key):
        return []
    out = []
    for mc in mots_cles:
        for ville in villes:
            r = requests.get("https://api.adzuna.com/v1/api/jobs/fr/search/1", timeout=TIMEOUT, params={
                "app_id": aid, "app_key": key, "what": mc, "where": ville,
                "distance": distance_km, "results_per_page": 50, "max_days_old": 60})
            if r.status_code != 200:
                continue
            for o in r.json().get("results", []):
                of = offre(
                    o.get("title"), (o.get("company") or {}).get("display_name", ""),
                    (o.get("location") or {}).get("display_name", ""), o.get("description", ""),
                    o.get("redirect_url", ""), "Adzuna", (o.get("created") or "")[:10],
                    o.get("contract_type", ""))
                if o.get("latitude") and o.get("longitude"):
                    of["coords"] = {"lat": float(o["latitude"]), "lon": float(o["longitude"])}
                out.append(of)
    return out


# ---------------------------------------------------------------- Liens et fichiers
def _parseur() -> str:
    """lxml si installé (plus rapide), sinon le parseur intégré à Python."""
    try:
        import lxml  # noqa: F401
        return "lxml"
    except ImportError:
        return "html.parser"


def _jobposting(soup) -> dict | None:
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except Exception:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for it in items:
            if isinstance(it, dict) and it.get("@type") in ("JobPosting", ["JobPosting"]):
                return it
    return None


def depuis_url(url: str) -> dict:
    from bs4 import BeautifulSoup
    r = requests.get(url, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, _parseur())
    jp = _jobposting(soup)
    if jp:
        org = jp.get("hiringOrganization") or {}
        loc = jp.get("jobLocation") or {}
        loc = loc[0] if isinstance(loc, list) and loc else loc
        addr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
        desc = BeautifulSoup(jp.get("description", ""), _parseur()).get_text("\n")
        return offre(jp.get("title"), org.get("name", "") if isinstance(org, dict) else str(org),
                     addr.get("addressLocality", "") if isinstance(addr, dict) else "", desc, url,
                     "Lien", (jp.get("datePosted") or "")[:10], str(jp.get("employmentType", "")))
    for t in soup(["script", "style", "nav", "footer", "header"]):
        t.decompose()
    titre = soup.title.get_text(strip=True) if soup.title else url
    texte = soup.get_text("\n", strip=True)
    return offre(titre, "", "", texte[:15000], url, "Lien")


def depuis_texte(texte: str, nom: str = "") -> dict:
    """Texte copié-collé. Lignes facultatives reconnues : « Entreprise : … », « Lieu : … », « Lien : … »."""
    lignes = [l.strip() for l in texte.splitlines() if l.strip()]
    champs = {}
    for l in lignes[:15]:
        m = re.match(r"^(entreprise|société|societe|lieu|ville|lien|url)\s*:\s*(.+)$", l, re.I)
        if m:
            champs[m.group(1).lower()] = m.group(2).strip()
    titre = next((l for l in lignes if not re.match(r"^(entreprise|société|societe|lieu|ville|lien|url)\s*:", l, re.I)), nom)
    entreprise = champs.get("entreprise") or champs.get("société") or champs.get("societe") or ""
    ville = champs.get("lieu") or champs.get("ville") or ""
    url = champs.get("lien") or champs.get("url") or ""
    return offre(titre, entreprise, ville, texte, url, f"Fichier {nom}")


def depuis_dossier(dossier: Path) -> list[dict]:
    out = []
    if not dossier.exists():
        return out
    for f in sorted(dossier.glob("*.txt")):
        if f.name == "liens.txt":
            continue
        out.append(depuis_texte(f.read_text(encoding="utf-8", errors="ignore"), f.name))
    liens = dossier / "liens.txt"
    if liens.exists():
        for url in (l.strip() for l in liens.read_text(encoding="utf-8").splitlines()):
            if url.startswith(("http://", "https://")):
                try:
                    out.append(depuis_url(url))
                except Exception as e:
                    print(f"  ! lien illisible ({e.__class__.__name__}) : {url} — copie le texte dans offres/ à la place")
    return out


# Sites qui republient les offres d'autres entreprises : on garde l'original quand il existe.
RELAIS = ("forums talents handicap", "handicap job", "handi job", "cabinet de recrutement de travailleurs handicap",
          "jobteaser", "wizbii", "hellowork", "indeed", "meteojob")


def _simple(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in s if c.isalnum() or c == " ")


def norm_entreprise(e: str) -> str:
    s = _simple(e)
    s = re.sub(r"\b(groupe|group|france|sas|sa|sarl|en)\b", " ", s)
    return re.sub(r"\s+", "", s)


def norm_titre(t: str) -> str:
    s = (t or "").lower()
    s = re.sub(r"\(?\b[fh]\s*/\s*[hf]\b\)?", " ", s)                   # (F/H), H/F
    s = re.sub(r"\b(stage|stagiaire|offre de stage|internship)\b", " ", s)
    s = re.sub(r"\b\d+\s*(?:à|a|-|–)?\s*\d*\s*mois\b", " ", s)            # « 3 mois », « 3 à 6 mois »
    s = re.sub(r"\b(lille|nord|hauts[- ]de[- ]france)\b", " ", s)
    s = _simple(s)
    s = re.sub(r"\b(developpeurse|developpeuse|developpeur|developpeurs)\b", "developpeur", s)
    return re.sub(r"\s+", " ", s).strip()


def est_relais(o: dict) -> bool:
    e = (o.get("entreprise") or "").lower()
    return any(r in e for r in RELAIS)


def cle_doublon(o: dict) -> str:
    return norm_entreprise(o.get("entreprise", "")) + "|" + norm_titre(o.get("titre", ""))


def dedoublonner(offres: list[dict]) -> list[dict]:
    """Supprime les doublons : même lien, même entreprise + même poste (« Sopra Steria » = « Sopra-Steria »),
    et les reprises d'offres par des sites relais (ex. Forums Talents Handicap) quand l'original est là."""
    vus, titres, out = set(), set(), []
    for o in sorted(offres, key=est_relais):          # les originaux d'abord, les relais ensuite
        cles = {c for c in (o.get("url"), o["id"], cle_doublon(o)) if c}
        if cles & vus or (est_relais(o) and norm_titre(o.get("titre", "")) in titres):
            continue
        vus |= cles
        titres.add(norm_titre(o.get("titre", "")))
        out.append(o)
    return out


# ---------------------------------------------------------------- description complète (Adzuna)
NAVIGATEUR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/131.0 Safari/537.36", "Accept-Language": "fr-FR,fr;q=0.9"}


def completer_description(o: dict) -> bool:
    """L'API Adzuna ne renvoie qu'un extrait (~500 caractères) : on lit l'annonce entière sur adzuna.fr.
    Renvoie True si la description a été complétée. Ne plante jamais (on garde l'extrait sinon)."""
    import time
    url = o.get("url") or ""
    d = (o.get("description") or "").rstrip()
    if "adzuna." not in url or not (d.endswith(("…", "...")) or len(d) < 600):
        return False
    try:
        from bs4 import BeautifulSoup
        for essai in range(3):
            r = requests.get(url.split("?")[0], headers=NAVIGATEUR, timeout=TIMEOUT)
            if r.status_code == 429:                   # trop de requêtes : on patiente
                time.sleep(5 * (essai + 1))
                continue
            break
        if r.status_code != 200:
            return False
        soup = BeautifulSoup(r.text, _parseur())
        jp = _jobposting(soup)
        texte = BeautifulSoup(jp.get("description", ""), _parseur()).get_text("\n") if jp else ""
        if len(texte) < len(d):
            zone = soup.find("main") or soup.body
            for t in zone(["script", "style", "nav", "footer", "header", "aside"]):
                t.decompose()
            texte = zone.get_text("\n", strip=True)
        if len(texte) > len(d) + 100:
            o["description"] = re.sub(r"\n{3,}", "\n\n", texte.strip())[:15000]
            o["description_complete"] = True
            time.sleep(1)                              # politesse envers le site
            return True
    except Exception as e:
        print(f"    ! annonce complète illisible ({e.__class__.__name__}) : {url}")
    return False


# ---------------------------------------------------------------- pistes déjà repérées (data/offres_initiales.json)
def pistes_reperees(chemin: Path) -> list[dict]:
    """Charge les pistes déjà repérées (offres_initiales.json et data/pistes_*.json),
    sauf « Pas possible » et « Déjà envoyée »."""
    dossier = chemin if chemin.is_dir() else chemin.parent
    fichiers = [dossier / "offres_initiales.json"] + sorted(dossier.glob("pistes_*.json"))
    tout = []
    for f in fichiers:
        if f.exists():
            tout += json.loads(f.read_text(encoding="utf-8"))
    res = []
    for p in tout:
        verdict = (p.get("verdict") or "").lower()
        if verdict.startswith("pas possible") or "déjà" in verdict or p.get("statut"):
            continue
        spontanee = (p.get("type") or "").lower().startswith("spont")
        desc = "\n".join(x for x in [
            f"Type : {'candidature spontanée' if spontanee else 'offre publiée'}",
            f"Lieu : {p.get('ville', '')}",
            f"Durée : {p.get('duree', '')}" if p.get("duree") and not p["duree"].lower().startswith("non") else "",
            f"Niveau : {p.get('niveau', '')}" if p.get("niveau") and not p["niveau"].lower().startswith("non") else "",
            f"Technologies : {p.get('technos', '')}" if p.get("technos") else "",
            f"Rémunération : {p.get('remuneration', '')}" if p.get("remuneration") else "",
        ] if x)
        o = offre(p.get("poste") or "Stage informatique", p.get("entreprise", ""), p.get("ville", ""), desc,
                  url=p.get("lien", ""), source="pistes repérées", contrat="Stage")
        o["zone_connue"] = p.get("zone", "")
        o["notes"] = p.get("raison", "")
        o["verdict_connu"] = p.get("verdict", "")
        res.append(o)
    return res
