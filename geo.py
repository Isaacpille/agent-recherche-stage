"""Localisation des offres : coordonnées des villes et zones calculées à partir de TA ville.

Les coordonnées viennent de l'API officielle des communes (geo.api.gouv.fr, gratuite, sans clé).
Elles sont mises en cache dans data/geocache.json pour ne pas redemander deux fois la même ville.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from pathlib import Path

import requests

ICI = Path(__file__).parent
CACHE = ICI / "data" / "geocache.json"
API = "https://geo.api.gouv.fr/communes"
TELETRAVAIL = ["télétravail", "teletravail", "full remote", "100% remote", "remote", "à distance", "a distance"]
_cache: dict | None = None


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


def _charger() -> dict:
    global _cache
    if _cache is None:
        _cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    return _cache


def _sauver() -> None:
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(_charger(), ensure_ascii=False, indent=0), encoding="utf-8")


def nettoyer_ville(lieu: str) -> tuple[str, str]:
    """« 59 - Douai » -> ('Douai', '59') ; « Lille (59) » -> ('Lille', '59') ; « Paris 8e Arrondissement » -> ('Paris', '')."""
    lieu = (lieu or "").strip()
    dep = ""
    m = re.match(r"^(\d{2,3}|2[AB])\s*-\s*(.+)$", lieu)
    if m:
        dep, lieu = m.group(1), m.group(2)
    m = re.search(r"\((\d{2,3}|2[AB])\)", lieu)
    if m:
        dep = dep or m.group(1)
        lieu = lieu[: m.start()]
    lieu = re.split(r",|\s+-\s+|\s+\d+(?:er|e|ème)?\s+arrondissement", lieu, flags=re.I)[0]
    lieu = re.sub(r"\b(cedex|centre|france)\b.*$", "", lieu, flags=re.I).strip(" -")
    return lieu, dep


def coordonnees(ville: str, departement: str = "") -> dict | None:
    """{'nom', 'lat', 'lon', 'dep'} pour une commune française, ou None."""
    nom, dep = nettoyer_ville(ville)
    dep = departement or dep
    if not nom or len(nom) < 2:
        return None
    cle = f"{_sans_accents(nom)}|{dep}"
    c = _charger()
    if cle in c:
        return c[cle]
    params = {"nom": nom, "fields": "nom,centre,codeDepartement,population", "boost": "population", "limit": 5}
    if dep:
        params["codeDepartement"] = dep
    try:
        r = requests.get(API, params=params, timeout=10)
        res = r.json() if r.status_code == 200 else []
    except Exception:
        return None  # pas de réseau : on réessaiera la prochaine fois
    exacts = [x for x in res if _sans_accents(x.get("nom", "")) == _sans_accents(nom)] or res
    val = None
    if exacts and exacts[0].get("centre"):
        x = exacts[0]
        lon, lat = x["centre"]["coordinates"]
        val = {"nom": x["nom"], "lat": lat, "lon": lon, "dep": x.get("codeDepartement", "")}
    c[cle] = val
    _sauver()
    return val


def distance_km(a: dict, b: dict) -> float:
    """Distance à vol d'oiseau entre deux points {'lat', 'lon'}."""
    r = 6371.0
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


# ------------------------------------------------------------------ zones
def zones(profil: dict) -> list[dict]:
    """Zones construites à partir de la section « recherche » du profil, de la plus prioritaire à la moins prioritaire."""
    rech = profil.get("recherche") or {}
    base = rech.get("ville") or {}
    rayon = int(rech.get("rayon_km", 25))
    out = []
    if base.get("lat") is not None:
        out.append({"nom": f"{base['nom']} (≤ {rayon} km)", "poids": 100, "centre": base, "rayon": rayon})
        large = int(rech.get("rayon_elargi_km", round(rayon * 1.5)))
        if large > rayon:
            out.append({"nom": f"{base['nom']} (≤ {large} km)", "poids": 75, "centre": base, "rayon": large})
    for v in rech.get("autres_villes") or []:
        if v.get("lat") is not None:
            out.append({"nom": f"{v['nom']} (≤ {int(v.get('rayon_km', 15))} km)", "poids": int(v.get("poids", 65)),
                        "centre": v, "rayon": int(v.get("rayon_km", 15))})
    if rech.get("teletravail", True):
        out.append({"nom": "Télétravail", "poids": 60})
    return out


def zone_de(ville: str, texte: str, profil: dict, coords: dict | None = None) -> tuple[str, int, float | None]:
    """(nom de zone, poids, distance à ta ville en km) pour une offre."""
    zs = zones(profil)
    base = (profil.get("recherche") or {}).get("ville") or {}
    pt = coords if coords and coords.get("lat") is not None else (coordonnees(ville) if ville else None)
    if pt is None and texte:
        # pas de ville : on cherche un « Ville (59) » dans le texte de l'annonce
        for m in re.finditer(r"([A-ZÉÈÎ][\w'’\-]+(?:[ \-][A-Za-zÉÈéèêîô'’\-]+){0,3})\s*\((\d{2,3}|2[AB])\)", texte):
            pt = coordonnees(m.group(1), m.group(2))
            if pt:
                break
    if pt is None and texte:
        # sinon, on cherche le nom d'une des villes de ton profil dans le texte
        t = _sans_accents(texte)
        for z in zs:
            c = z.get("centre")
            if c and re.search(r"(?<![a-z])" + re.escape(_sans_accents(c["nom"])) + r"(?![a-z])", t):
                pt = c
                break
    dist = distance_km(base, pt) if pt and base.get("lat") is not None else None
    if pt:
        candidates = [z for z in zs if z.get("centre") and distance_km(z["centre"], pt) <= z["rayon"]]
        if candidates:
            z = max(candidates, key=lambda z: z["poids"])
            return z["nom"], z["poids"], dist
    if any(m in _sans_accents(texte) for m in TELETRAVAIL) and any(z["nom"] == "Télétravail" for z in zs):
        return "Télétravail", 60, dist
    if pt:
        return "Plus loin", 10, dist
    return "Inconnue", 0, None
