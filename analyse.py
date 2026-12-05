"""Lecture et notation des offres.

Deux moteurs :
  - « IA » : Claude lit l'offre, comprend le besoin réel de l'entreprise et note la compatibilité
    (nécessite ANTHROPIC_API_KEY) ;
  - « règles » : analyse locale par mots-clés, toujours disponible, sert aussi de garde-fou.
"""
from __future__ import annotations

import json
import os
import re

import requests

import geo

API_URL = "https://api.anthropic.com/v1/messages"
MODELE = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")


def _norm(s: str) -> str:
    return (s or "").lower().replace("’", "'")


# ------------------------------------------------------------------ règles locales
RE_MOIS = re.compile(r"(\d{1,2})\s*(?:(?:à|a|-|–)\s*(\d{1,2})\s*)?mois")
RE_SEM = re.compile(r"(\d{1,2})\s*(?:(?:à|a|-|–)\s*(\d{1,2})\s*)?semaines")
NIVEAUX = [(re.compile(r"bac\s*\+\s*(\d)"), None),
           (re.compile(r"master\s*2|\bm2\b|école d'ingénieur|ecole d'ingenieur|élève ingénieur|eleve ingenieur|fin d'études|fin d'etudes"), 5),
           (re.compile(r"master\s*1|\bm1\b|\bmaster\b"), 4),
           (re.compile(r"\bbut\s*3|licence|bachelor"), 3),
           (re.compile(r"\bbut\b|\bdut\b|\bbts\b"), 2)]


def niveaux_demandes(t: str) -> list[int]:
    """Niveaux (Bac+N) cités dans l'offre."""
    out = []
    for rx, n in NIVEAUX:
        for m in rx.finditer(t):
            out.append(int(m.group(1)) if n is None else n)
    return [n for n in out if 1 <= n <= 8]


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


RE_PLAFOND = re.compile(r"(?:jusqu'?\s*(?:à|a)|maximum|max\.?|au plus)\s*(\d{1,2})\s*mois")
RE_PLANCHER = re.compile(r"(?:minimum|min\.?|au moins|à partir de|a partir de|sup(?:érieur)?\s*(?:à|a)|de plus de)\s*(\d{1,2})\s*mois")


def duree_en_semaines(texte: str) -> tuple[float | None, float | None]:
    t = _norm(texte)
    vals = []
    # « jusqu'à 6 mois » : un stage plus court est possible ; « minimum 2 mois » : on part de 2
    for m in RE_PLAFOND.finditer(t):
        vals.append((4.0, int(m.group(1)) * 4.33))
    for m in RE_PLANCHER.finditer(t):
        vals.append((int(m.group(1)) * 4.33, int(m.group(1)) * 4.33))
    t = RE_PLAFOND.sub(" ", RE_PLANCHER.sub(" ", t))
    for m in RE_MOIS.finditer(t):
        a = int(m.group(1)); b = int(m.group(2) or a)
        if 1 <= a <= 12:
            vals.append((a * 4.33, b * 4.33))
    for m in RE_SEM.finditer(t):
        a = int(m.group(1)); b = int(m.group(2) or a)
        if 2 <= a <= 30:
            vals.append((a, b))
    if not vals:
        return None, None
    return min(v[0] for v in vals), max(v[1] for v in vals)


RE_FIN_ETUDES = re.compile(r"fin d'[ée]tudes?|dernière année|derniere annee|master\s*2|\bm2\b|école d'ing[ée]nieurs?|ecole d'ingenieurs?|"
                           r"élève[- ]ing[ée]nieur|eleve[- ]ingenieur|cycle ing[ée]nieur|bac\s*\+\s*5|ingénieur-e|ingénieur\(e\)")


def exclusion(t: str, profil: dict, dmin: float | None) -> str | None:
    """Raison d'éliminer l'offre d'office (stage incompatible avec TA formation), ou None."""
    mon_niveau = int((profil.get("formation") or {}).get("niveau_bac_plus", 2))
    demandes = niveaux_demandes(t)
    accepte_mon_niveau = any(n <= mon_niveau + 1 for n in demandes)
    if RE_FIN_ETUDES.search(t) and not accepte_mon_niveau:
        return "Stage de fin d'études / Bac+5 (école d'ingé, Master 2) : pas pour toi."
    if demandes and min(demandes) >= mon_niveau + 2:
        return f"Niveau Bac+{min(demandes)} minimum demandé (tu es Bac+{mon_niveau})."
    smax = profil["stage"]["duree_semaines_max"]
    if dmin is not None and dmin >= max(21, smax * 2.1):        # 5 mois et plus
        return f"Stage d'au moins {dmin / 4.33:.0f} mois : trop long pour toi ({smax} semaines max)."
    return None


def tronquee(o: dict) -> bool:
    """Description coupée par la source (Adzuna renvoie ~500 caractères terminés par « … »)."""
    d = (o.get("description") or "").rstrip()
    return d.endswith(("…", "...")) or (0 < len(d) < 600 and o.get("source") == "Adzuna")


def zone_offre(o: dict, texte: str, profil: dict) -> tuple[str, int]:
    """Zone de l'offre, calculée à partir de la distance entre l'offre et TA ville (voir geo.py)."""
    connue = (o.get("zone_connue") or "").strip()
    if connue:
        for z in geo.zones(profil):
            if _norm(connue).startswith(_norm(z["nom"]).split(" (")[0]):
                return (z["nom"], z["poids"])
    nom, poids, dist = geo.zone_de(o.get("ville", ""), texte, profil, o.get("coords"))
    if dist is not None:
        o["distance_km"] = round(dist)
    return (nom, poids)


def competences(profil: dict) -> list[str]:
    c = profil.get("competences", {})
    return [x for k in ("langages", "frameworks", "outils", "bdd") for x in (c.get(k) or []) if x]


def analyse_regles(o: dict, profil: dict) -> dict:
    texte = " ".join([o.get("titre", ""), o.get("entreprise", ""), o.get("ville", ""), o.get("contrat", ""), o.get("description", "")])
    t = _norm(texte)
    raisons, score = [], 0

    est_stage = "stage" in t or "stagiaire" in t or "intern" in t
    alternance = bool(re.search(r"alternance|apprentissage|apprenti", t))
    if re.search(r"alternance|apprentissage|apprenti", _norm(o.get("titre", ""))) or (alternance and not est_stage):
        return _resultat(o, 0, "Pas possible", ["Offre en alternance, pas en stage."], "alternance", texte, profil)
    if not est_stage:
        raisons.append("Ce n'est pas une offre de stage (CDI/CDD) : piste pour une candidature spontanée seulement.")
        score -= 25

    # Durée (30 pts)
    dmin, dmax = duree_en_semaines(texte)
    raison_exclue = exclusion(t, profil, dmin)
    if raison_exclue:
        res = _resultat(o, 0, "Pas possible", [raison_exclue], "non", texte, profil)
        res.update({"duree": "Non compatible", "niveau_requis": "Non compatible"})
        return res
    smax = profil["stage"]["duree_semaines_max"]
    duree_txt = "Non précisée" if dmin is None else (
        f"{dmin:.0f} sem." if dmax is None or abs(dmax - dmin) < 1 else f"{dmin:.0f} à {dmax:.0f} sem.")
    if dmin is None:
        score += 10; raisons.append("Durée non précisée : à demander.")
        duree = "inconnue"
    elif dmin <= smax + 1:
        score += 30; raisons.append(f"Durée compatible (dès {dmin:.0f} semaines).")
        duree = "oui"
    elif dmin <= max(18, smax * 1.8):  # un peu plus long : souvent réductible
        score += 18; raisons.append(f"Durée un peu longue ({dmin:.0f} sem.) : proposer {smax} semaines.")
        duree = "négociable"
    else:
        score += 4; raisons.append(f"Durée longue ({dmin / 4.33:.0f} mois) : peu de chances de la réduire.")
        duree = "non"

    # Niveau (25 pts) : comparé à TON niveau (formation.niveau_bac_plus)
    mon_niveau = int((profil.get("formation") or {}).get("niveau_bac_plus", 2))
    demandes = niveaux_demandes(t)
    if not demandes:
        score += 10; raisons.append("Niveau non précisé."); niveau = "Non précisé"
    elif min(demandes) <= mon_niveau:
        score += 25; raisons.append(f"Niveau Bac+{mon_niveau} accepté."); niveau = f"Bac+{min(demandes)} et plus"
    else:
        score += 5; raisons.append(f"Niveau Bac+{min(demandes)} demandé (tu es Bac+{mon_niveau})."); niveau = f"Bac+{min(demandes)}"

    # Lieu (20 pts)
    zone, poids = zone_offre(o, texte, profil)
    score += round(poids * 0.2) if poids else 8
    if zone == "Plus loin":
        score -= 20
        raisons.append(f"Loin de chez toi (≈ {o.get('distance_km', '?')} km) : hors de tes zones.")
    else:
        raisons.append(f"Zone : {zone}" + (f" (≈ {o['distance_km']} km)." if o.get("distance_km") is not None else "."))

    # Compétences (15 pts)
    comp = [c for c in competences(profil) if re.search(r"(?<![\w'.])" + re.escape(_norm(c)) + r"(?![\w'+#])", t)]
    score += min(15, 4 * len(comp))
    if comp:
        raisons.append("Technos que tu connais : " + ", ".join(comp) + ".")

    # Métier visé : développement web / applications / SQL (bonus) ; support IT pur (malus)
    cible = profil.get("metier_cible") or {}
    if any(_norm(m) in t for m in cible.get("favoriser", [])):
        score += 5
    if any(_norm(m) in t for m in cible.get("eviter", [])) and not re.search(r"développ|developp", t):
        score -= 15; raisons.append("Plutôt du support IT que du développement : plan B.")
        support_pur = True
    else:
        support_pur = False

    # Bonus (10 pts)
    if re.search(r"gratification|rémunér|€|euros", t):
        score += 5
    debut = str((profil.get("stage") or {}).get("debut", ""))
    mois = MOIS[int(debut[5:7]) - 1] if re.match(r"\d{4}-\d{2}", debut) else ""
    if re.search((mois + "|" if mois else "") + r"dès que possible|asap", t):
        score += 5

    if any(_norm(e) in t for e in profil.get("entreprises_prioritaires", [])):
        score += 10; raisons.append("Entreprise prioritaire.")
    score = max(0, min(100, score))
    verdict = "Possible" if score >= 70 else "À négocier" if score >= 55 else "Pas possible"
    if verdict == "Possible" and (o.get("verdict_connu") or "").lower().startswith(("à négocier", "à vérifier")):
        verdict = (o.get("verdict_connu") or "").split(" (")[0]
    if (o.get("verdict_connu") or "").lower().startswith("plan b"):
        support_pur = True
    if support_pur and verdict != "Pas possible":
        verdict = "Plan B"
    if (verdict != "Pas possible" or score >= 40) and dmin is None and not demandes:
        verdict = "À vérifier"
        raisons.append("Niveau et durée absents" + (" (annonce tronquée par la source)" if tronquee(o) else "") +
                       " : ouvre le lien et vérifie avant de postuler.")
    res = _resultat(o, score, verdict, raisons, duree, texte, profil, technos=comp)
    res.update({"duree": duree_txt, "niveau_requis": niveau})
    return res


def _besoin(texte: str, titre: str = "") -> str:
    lignes = [l.strip(" -•*·\t") for l in texte.splitlines()]
    lignes = [l for l in lignes if l and l != titre.strip() and not re.match(r"^(entreprise|société|lieu|ville|lien)\s*:", l, re.I)]
    utiles = [l for l in lignes if 25 < len(l) < 220 and re.search(
        r"\b(développ|concev|maint|particip|réalis|créer|mettre en place|intégr|tester|automatis|migrer)", _norm(l))]
    return " / ".join(utiles[:4]) or "Non détaillé dans l'annonce."


def _resultat(o, score, verdict, raisons, duree, texte, profil, technos=None) -> dict:
    zone, _ = zone_offre(o, texte, profil)
    return {"ville": o.get("ville") or "", "distance_km": o.get("distance_km"), "score": score, "verdict": verdict, "raisons": raisons, "compatible_duree": duree,
            "zone": zone, "technos": technos or [], "besoin_reel": _besoin(o.get("description", ""), o.get("titre", "")),
            "angle_candidature": "", "questions_a_poser": [], "moteur": "règles"}


# ------------------------------------------------------------------ IA (Claude)
SYSTEME = """Tu es un conseiller en recherche de stage pour un étudiant.
Tu lis une offre et tu réponds UNIQUEMENT par un objet JSON valide, sans texte autour.
Sois factuel : n'invente rien qui n'est pas dans l'offre ; écris "inconnu" si l'info manque."""

CONSIGNE = """PROFIL DE L'ÉTUDIANT :
{profil}

OFFRE :
Titre : {titre}
Entreprise : {entreprise}
Lieu : {ville}
Contrat : {contrat}
Lien : {url}
---
{description}
---

Réponds avec ce JSON :
{{
  "entreprise": "nom réel si trouvable",
  "poste": "intitulé court",
  "ville": "ville du poste",
  "type_contrat": "stage | alternance | CDI | CDD | autre",
  "duree": "telle qu'annoncée",
  "niveau_requis": "tel qu'annoncé",
  "technos": ["..."],
  "besoin_reel": "2-3 phrases : quel problème concret l'entreprise veut résoudre avec ce stagiaire",
  "missions": ["..."],
  "compatible_duree": "oui | négociable | non | inconnu",
  "compatible_niveau": "oui | limite | non | inconnu",
  "score": 0-100,
  "verdict": "Possible | À négocier | À vérifier | Pas possible",
  "raisons": ["3 à 5 raisons courtes du score"],
  "angle_candidature": "comment l'étudiant doit se présenter pour répondre à CE besoin (2 phrases)",
  "questions_a_poser": ["questions utiles à poser au recruteur"]
}}
Barème du score : durée compatible avec {smin}-{smax} semaines à partir du {debut} (30), niveau Bac+{niveau} accepté (25),
lieu selon les zones et poids du profil (20), technos en commun (15), gratification / dates claires (10).
Une alternance ou un stage de 6 mois non négociable = "Pas possible"."""


def analyse_ia(o: dict, profil: dict) -> dict | None:
    cle = os.getenv("ANTHROPIC_API_KEY")
    if not cle:
        return None
    prompt = CONSIGNE.format(
        profil=json.dumps({"formation": profil.get("formation"), "stage": profil.get("stage"),
                           "zones": [{"nom": z["nom"], "poids": z["poids"]} for z in geo.zones(profil)],
                           "competences": profil.get("competences")}, ensure_ascii=False),
        titre=o.get("titre", ""), entreprise=o.get("entreprise", ""), ville=o.get("ville", ""),
        contrat=o.get("contrat", ""), url=o.get("url", ""), description=o.get("description", "")[:12000],
        smin=profil["stage"]["duree_semaines_min"], smax=profil["stage"]["duree_semaines_max"],
        debut=profil["stage"].get("debut", "?"), niveau=(profil.get("formation") or {}).get("niveau_bac_plus", 2))
    r = requests.post(API_URL, timeout=90, headers={
        "x-api-key": cle, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={"model": MODELE, "max_tokens": 1500, "system": SYSTEME,
              "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    texte = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
    return extraire_json(texte)


def extraire_json(texte: str) -> dict | None:
    m = re.search(r"\{.*\}", texte, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def analyser(o: dict, profil: dict) -> dict:
    """Analyse une offre : IA si disponible, règles sinon. Les règles servent de garde-fou."""
    regles = analyse_regles(o, profil)
    try:
        ia = analyse_ia(o, profil)
    except Exception as e:
        print(f"  ! analyse IA impossible ({e.__class__.__name__}), analyse par règles")
        ia = None
    if not ia:
        return regles
    ia["moteur"] = "IA"
    ia["zone"] = regles["zone"] if regles["zone"] != "Inconnue" else ia.get("zone", "Inconnue")
    try:
        ia["score"] = int(ia.get("score", regles["score"]))
    except (TypeError, ValueError):
        ia["score"] = regles["score"]
    # garde-fous : une alternance n'est jamais proposée comme stage
    if regles["compatible_duree"] == "alternance" or str(ia.get("type_contrat", "")).lower().startswith("altern"):
        ia["score"], ia["verdict"] = 0, "Pas possible"
    for k in ("entreprise", "poste", "ville"):
        if ia.get(k) and ia[k] != "inconnu":
            o.setdefault("_ia_" + k, ia[k])
    return ia
