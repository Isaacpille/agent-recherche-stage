"""Préparation des candidatures, mise à jour du tableau de suivi et envoi (sur confirmation)."""
from __future__ import annotations

import os
import re
import smtplib
import ssl
import urllib.parse
from datetime import date
from email.message import EmailMessage
from pathlib import Path

import requests
from openpyxl import load_workbook
from openpyxl.styles import Font

from analyse import API_URL, MODELE

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def _profil_local() -> dict:
    import yaml
    f = Path(__file__).parent / "profil.yaml"
    return yaml.safe_load(f.read_text(encoding="utf-8")) if f.exists() else {}


def zone_tableau(zone: str) -> str:
    """« 1 - Ma ville (≤ 25 km) », « 2 - … » : le numéro suit l'ordre de priorité de tes zones."""
    import geo
    noms = [z["nom"] for z in geo.zones(_profil_local())]
    if zone in noms:
        return f"{noms.index(zone) + 1} - {zone}"
    return f"{len(noms) + 1} - {zone or 'Inconnue'}"


def date_debut(st: dict) -> str:
    """'2027-04-12' -> 'à partir du 12 avril 2027'."""
    d = str(st.get("debut", ""))
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", d)
    if not m:
        return "dès que possible"
    a, mo, j = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f"à partir du {'1er' if j == 1 else j} {MOIS[mo - 1]} {a}"


def a_l(etab: str) -> str:
    """« à l'IUT… », « au Lycée… »."""
    if not etab:
        return ""
    return ("à l'" if etab[0].lower() in "aeiouyéèêàâîôûh" else "au ") + etab


def accords(idt: dict) -> dict:
    f = str(idt.get("genre", "m")).lower().startswith("f")
    return {"etudiant": "Étudiante" if f else "Étudiant", "heureux": "heureuse" if f else "heureux"}


def slug(s: str) -> str:
    s = re.sub(r"[^\w\- ]", "", s or "offre", flags=re.U).strip().replace(" ", "_")
    return s[:40] or "offre"


def nom_entreprise(o: dict, a: dict) -> str:
    return a.get("entreprise") if a.get("entreprise") not in (None, "", "inconnu") else (o.get("entreprise") or "Entreprise (à préciser)")


def nettoyer_titre(t: str) -> str:
    """« Stage : Stage – 3 mois – Développeur Python – Supervision F/H » -> « Développeur Python – Supervision »."""
    s = (t or "").strip()
    for _ in range(3):
        s = re.sub(r"^(offre de\s+)?stage\s*[:\-–—]\s*", "", s, flags=re.I)
        s = re.sub(r"^\d+\s*(?:à|a|-)?\s*\d*\s*mois\s*[:\-–—]\s*", "", s, flags=re.I)
    s = re.sub(r"\s*\(?\b[FH]\s*/\s*[HF]\b\)?", "", s)
    for _ in range(2):
        s = re.sub(r"\s*[\-–—]?\s*\(?\bstage\b\)?\s*$", "", s, flags=re.I)
        s = re.sub(r"\s*[\-–—]\s*$", "", s).strip()
    return s or (t or "").strip()


def poste(o: dict, a: dict) -> str:
    brut = a.get("poste") if a.get("poste") not in (None, "", "inconnu") else (o.get("titre") or "Stage développeur")
    return nettoyer_titre(brut)


# ------------------------------------------------------------------ rédaction
def _modele_lettre(o, a, p) -> tuple[str, str]:
    idt, f, st = p["identite"], p["formation"], p["stage"]
    acc = accords(idt)
    ent, pos = nom_entreprise(o, a), poste(o, a)
    techs = ", ".join(a.get("technos") or []) or ", ".join((p["competences"].get("langages") or [])[:4])
    spontanee = "spontan" in (pos + " " + o.get("description", "")).lower()
    sujet = re.sub(r"^(candidature spontanée\s*[—-]\s*)?(stage\s*[:—-]?\s*)?", "", pos, flags=re.I) or "stage"
    accroche = ("Je me permets de vous adresser une candidature spontanée : votre activité et votre implantation "
                "dans la région correspondent exactement au stage que je recherche." if spontanee
                else "Votre offre a retenu mon attention.")
    citez = "que vous utilisez" if spontanee else "que vous citez"
    projets = p.get("projets") or []
    phrase_projet = (f" Parmi mes projets : {projets[0][0].lower() + projets[0][1:]}." if projets else "")
    debut = date_debut(st)
    nom_parcours = re.sub(r"^parcours\s*([A-Z]\b)?\s*[\-–—:]?\s*", "", str(f.get("parcours") or ""), flags=re.I).strip()
    parcours = f", parcours {nom_parcours}" if nom_parcours else ""
    duree = f"{st['duree_semaines_min']} à {st['duree_semaines_max']} semaines" if st['duree_semaines_min'] != st['duree_semaines_max'] else f"{st['duree_semaines_max']} semaines"
    lettre = f"""{idt['prenom']} {idt['nom']}
{idt.get('email', '')} {('— ' + str(idt['telephone'])) if idt.get('telephone') else ''}

À l'attention du service recrutement — {ent}

Objet : {'Candidature spontanée' if spontanee else 'Candidature au poste « ' + pos + ' »'} — stage de {duree} {debut}{' (' + sujet + ')' if spontanee else ''}

Madame, Monsieur,

{acc['etudiant']} en {f['diplome']}{parcours} {a_l(f.get('etablissement', ''))}, je recherche un stage conventionné de {duree} {debut}. {accroche}

Pendant ma formation, j'ai travaillé en projet sur des sujets concrets.{phrase_projet} Les technologies {citez} ({techs}) font partie de celles que j'ai pratiquées, ce qui me permettra d'être rapidement utile à votre équipe.

Je serais {acc['heureux']} d'échanger avec vous lors d'un entretien pour vous présenter mes projets{(' (' + idt['lien_projets'] + ')') if idt.get('lien_projets') else ''}.

Je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées.

{idt['prenom']} {idt['nom']}
"""
    mail = f"""Objet : Candidature {'spontanée ' if spontanee else ''}stage {f['diplome']} — {sujet if spontanee else pos} ({duree})

Bonjour,

{acc['etudiant']} en {f['diplome']} {a_l(f.get('etablissement', ''))}, je vous propose ma candidature {'spontanée pour un stage (' + sujet + ').' if spontanee else 'pour « ' + pos + ' ».'} Je suis disponible pour un stage conventionné de {duree} {debut}.

Vous trouverez en pièces jointes mon CV et ma lettre de motivation. Je reste disponible pour un entretien, en présentiel ou à distance.

Bien cordialement,
{idt['prenom']} {idt['nom']}
{idt.get('telephone', '')}
"""
    return lettre, mail


def rediger(o: dict, a: dict, p: dict) -> tuple[str, str]:
    """Lettre + e-mail. Avec l'IA : textes adaptés au besoin réel de l'entreprise."""
    cle = os.getenv("ANTHROPIC_API_KEY")
    if not cle:
        return _modele_lettre(o, a, p)
    consigne = f"""Rédige pour cet étudiant une lettre de motivation (250 mots max) puis un e-mail d'accompagnement (100 mots max), en français, ton sobre et professionnel, sans formule creuse.
La lettre doit répondre au besoin réel de l'entreprise et s'appuyer UNIQUEMENT sur les compétences et projets du profil (n'invente aucune expérience).
Sépare les deux textes par une ligne contenant uniquement ===MAIL===. L'e-mail commence par une ligne « Objet : ... ».

PROFIL : {p}
OFFRE : {o.get('titre')} — {nom_entreprise(o, a)} — {o.get('ville')}
BESOIN RÉEL : {a.get('besoin_reel')}
MISSIONS : {a.get('missions')}
ANGLE CONSEILLÉ : {a.get('angle_candidature')}"""
    try:
        r = requests.post(API_URL, timeout=90, headers={
            "x-api-key": cle, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": MODELE, "max_tokens": 1500, "messages": [{"role": "user", "content": consigne}]})
        r.raise_for_status()
        txt = "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")
        if "===MAIL===" in txt:
            lettre, mail = txt.split("===MAIL===", 1)
            return lettre.strip() + "\n", mail.strip() + "\n"
    except Exception as e:
        print(f"  ! rédaction IA impossible ({e.__class__.__name__}), modèle standard utilisé")
    return _modele_lettre(o, a, p)


def preparer_dossier(o: dict, a: dict, p: dict, racine: Path) -> Path:
    d = racine / f"{date.today():%Y%m%d}_{slug(nom_entreprise(o, a))}"
    d.mkdir(parents=True, exist_ok=True)
    lettre, mail = rediger(o, a, p)
    (d / "lettre_motivation.md").write_text(lettre, encoding="utf-8")
    (d / "email.txt").write_text(mail, encoding="utf-8")
    fiche = [f"# {poste(o, a)} — {nom_entreprise(o, a)}", "", f"Lien : {o.get('url') or '-'}",
             f"Score : {a.get('score')}/100 — {a.get('verdict')} (moteur : {a.get('moteur')})", "",
             "## Besoin réel", str(a.get("besoin_reel", "")), "", "## Pourquoi ce score"]
    fiche += [f"- {r}" for r in a.get("raisons", [])]
    if a.get("questions_a_poser"):
        fiche += ["", "## Questions à poser"] + [f"- {q}" for q in a["questions_a_poser"]]
    (d / "fiche_offre.md").write_text("\n".join(fiche) + "\n", encoding="utf-8")
    return d


# ------------------------------------------------------------------ tableau de suivi
def maj_tableau(xlsx: Path, o: dict, a: dict, statut: str, note: str = "", date_envoi: date | None = None,
                interactif: bool = True) -> int:
    """Ajoute ou met à jour la ligne de l'offre dans l'onglet Suivi. Ne touche pas aux formules."""
    wb = load_workbook(xlsx)
    ws = wb["Suivi"]
    ent, pos = nom_entreprise(o, a), poste(o, a)
    ligne = None
    for r in range(2, ws.max_row + 1):
        c = ws.cell(row=r, column=3).value
        if c and c.strip().lower() == ent.strip().lower() and (ws.cell(row=r, column=5).value or "").strip().lower() == pos.strip().lower():
            ligne = r; break
    if ligne is None:
        ligne = next((r for r in range(2, ws.max_row + 2) if not ws.cell(row=r, column=3).value), ws.max_row + 1)
        valeurs = {2: zone_tableau(a.get("zone") or ""),
                   3: ent, 4: a.get("ville") or o.get("ville", ""), 5: pos, 6: "Offre",
                   7: a.get("duree", ""), 8: a.get("niveau_requis", ""), 9: ", ".join(a.get("technos") or []),
                   10: "", 11: a.get("verdict", ""), 12: " ".join(a.get("raisons", []))[:500]}
        for col, v in valeurs.items():
            ws.cell(row=ligne, column=col, value=v)
        if o.get("url"):
            cell = ws.cell(row=ligne, column=18, value=o["url"])
            cell.hyperlink = o["url"]
            cell.font = Font(name="Arial", size=9, color="0563C1", underline="single")
        if a.get("distance_km") is not None or o.get("distance_km") is not None:
            ws.cell(row=ligne, column=20, value=a.get("distance_km") if a.get("distance_km") is not None else o.get("distance_km"))
        if ws.cell(row=ligne, column=15).value is None:
            ws.cell(row=ligne, column=15, value=f'=IF(N{ligne}="","",N{ligne}+7)')
            ws.cell(row=ligne, column=1, value=f'=IF(C{ligne}="","",ROW()-1)')
    ws.cell(row=ligne, column=13, value=statut)
    if date_envoi:
        ws.cell(row=ligne, column=14, value=date_envoi).number_format = "DD/MM/YYYY"
    if note:
        ws.cell(row=ligne, column=19, value=note)
    while True:
        try:
            wb.save(xlsx)
            break
        except PermissionError:
            if not interactif:
                raise
            input("  ! Le tableau est ouvert dans Excel : ferme-le puis appuie sur Entrée…")
    return ligne


# ------------------------------------------------------------------ envoi
def lien_mailto(dest: str, dossier: Path) -> str:
    mail = (dossier / "email.txt").read_text(encoding="utf-8")
    objet, _, corps = mail.partition("\n")
    objet = objet.replace("Objet :", "").strip()
    return f"mailto:{dest}?subject={urllib.parse.quote(objet)}&body={urllib.parse.quote(corps.strip())}"


def envoyer(dest: str, dossier: Path, pieces: list[Path]) -> None:
    """Envoi SMTP (Gmail : mot de passe d'application). Appelé uniquement après confirmation."""
    hote, user, mdp = os.getenv("SMTP_HOST", "smtp.gmail.com"), os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if not (user and mdp):
        raise RuntimeError("SMTP_USER / SMTP_PASSWORD non configurés")
    texte = (dossier / "email.txt").read_text(encoding="utf-8")
    objet, _, corps = texte.partition("\n")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, dest, objet.replace("Objet :", "").strip()
    msg.set_content(corps.strip())
    for f in pieces:
        if f.exists():
            msg.add_attachment(f.read_bytes(), maintype="application", subtype="pdf", filename=f.name)
    with smtplib.SMTP_SSL(hote, 465, context=ssl.create_default_context()) as s:
        s.login(user, mdp)
        s.send_message(msg)
