#!/usr/bin/env python3
"""Agent de recherche de stage : collecte, lit, comprend, trie, puis te demande avant de postuler.

Utilisation :
  python agent.py chercher            collecte toutes les sources, analyse, classe, puis étape finale
  python agent.py ajouter <lien|fichier.txt>   analyse une offre précise
  python agent.py classement          affiche le classement déjà calculé
  python agent.py postuler            étape finale : décider offre par offre
  python agent.py marquer "<Entreprise>" <statut>   ex. : marquer "Getlink (Eurotunnel)" Entretien
Options : --auto (aucune question, affiche seulement la shortlist)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

import sources
from analyse import analyser
from candidature import envoyer, lien_mailto, maj_tableau, nom_entreprise, poste, preparer_dossier

ICI = Path(__file__).parent
CACHE = ICI / "data" / "offres_analysees.json"
DOSSIER_OFFRES = ICI / "offres"
DOSSIER_CANDID = ICI / "candidatures"
XLSX = Path(os.getenv("SUIVI_XLSX", ICI / "Suivi_stages.xlsx"))


def charger_profil() -> dict:
    f = ICI / "profil.yaml"
    if not f.exists():
        sys.exit("Pas encore de profil : lance d'abord 0_configurer_profil.bat (ou : python configurer.py).")
    return yaml.safe_load(f.read_text(encoding="utf-8"))


def parametres_recherche(profil: dict) -> tuple[list[str], list[str], list[tuple[str, int]]]:
    """Mots-clés, départements (France Travail) et (ville, rayon) pour Adzuna, tirés du profil."""
    r = profil.get("recherche") or {}
    mots = r.get("mots_cles") or ["stage informatique", "stage développeur"]
    deps = [str(d) for d in (r.get("departements") or [])]
    villes = []
    if (r.get("ville") or {}).get("nom"):
        villes.append((r["ville"]["nom"], int(r.get("rayon_elargi_km") or r.get("rayon_km") or 25)))
    villes += [(v["nom"], int(v.get("rayon_km", 15))) for v in r.get("autres_villes") or [] if v.get("nom")]
    return mots, deps, villes


def charger_cache() -> dict:
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def sauver_cache(c: dict) -> None:
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")


def assurer_tableau() -> None:
    if not XLSX.exists():
        import subprocess
        subprocess.run([sys.executable, str(ICI / "build_tracker.py"), str(XLSX)], check=True)


# ------------------------------------------------------------------ étapes
def reanalyser_si_profil_change(profil: dict, cache: dict) -> int:
    """Si profil.yaml a changé (zones, compétences…), recalcule les scores sans perdre tes décisions."""
    import hashlib
    trace = ICI / "data" / "profil_utilise.txt"
    h = hashlib.sha1((ICI / "profil.yaml").read_bytes()).hexdigest()
    if trace.exists() and trace.read_text().strip() == h:
        return 0
    for l in cache.values():
        l["analyse"] = analyser(l["offre"], profil)
    if cache:
        sauver_cache(cache)
        print(f"Profil modifié : {len(cache)} offre(s) re-notée(s).")
    trace.parent.mkdir(exist_ok=True)
    trace.write_text(h)
    return len(cache)


def collecter(profil: dict) -> list[dict]:
    print("1/3 Collecte des offres…")
    lots = []
    mots, deps, villes = parametres_recherche(profil)
    for nom, f in [("France Travail", lambda: sources.france_travail(mots, deps)),
                   ("Adzuna", lambda: [o for v, r in villes for o in sources.adzuna(mots[:4], [v], r)]),
                   ("dossier offres/", lambda: sources.depuis_dossier(DOSSIER_OFFRES)),
                   ("pistes déjà repérées", lambda: sources.pistes_reperees(ICI / "data"))]:
        try:
            res = f()
        except Exception as e:
            print(f"  ! {nom} indisponible ({e.__class__.__name__}: {e})")
            res = []
        print(f"  {nom} : {len(res)} offre(s)")
        lots += res
    return sources.dedoublonner(lots)


def analyser_nouvelles(offres: list[dict], profil: dict, cache: dict) -> int:
    nouvelles = [o for o in offres if o["id"] not in cache]
    print(f"2/3 Lecture et compréhension de {len(nouvelles)} nouvelle(s) offre(s)…")
    a_completer = [o for o in nouvelles if "adzuna." in (o.get("url") or "")]
    if a_completer:
        print(f"  Lecture des annonces complètes sur Adzuna ({len(a_completer)}), ça peut prendre une minute…")
        ok = sum(sources.completer_description(o) for o in a_completer)
        print(f"  {ok}/{len(a_completer)} annonce(s) complétée(s).")
    for i, o in enumerate(nouvelles, 1):
        a = analyser(o, profil)
        cache[o["id"]] = {"offre": o, "analyse": a, "decision": None, "analyse_le": datetime.now().isoformat(timespec="minutes")}
        print(f"  [{i}/{len(nouvelles)}] {a.get('score', 0):>3}/100  {nom_entreprise(o, a)[:30]:30}  {poste(o, a)[:45]}")
    sauver_cache(cache)
    return len(nouvelles)


def classement(cache: dict, profil: dict, tout: bool = False) -> list[dict]:
    seuil = profil["tri"]["score_minimum_shortlist"]
    prio = [e.lower() for e in profil.get("entreprises_prioritaires", [])]
    est_prio = lambda x: any(e in (x["offre"].get("entreprise") or "").lower() for e in prio)
    lignes = sorted(cache.values(), key=lambda x: (not est_prio(x), -int(x["analyse"].get("score", 0))))
    uniques, vus = [], set()
    for l in sorted(lignes, key=lambda x: sources.est_relais(x["offre"])):
        c = sources.cle_doublon(l["offre"])
        t = sources.norm_titre(l["offre"].get("titre", ""))
        if c in vus or (sources.est_relais(l["offre"]) and t in vus):
            continue
        vus |= {c, t}
        uniques.append(l)
    lignes = sorted(uniques, key=lambda x: (not est_prio(x), -int(x["analyse"].get("score", 0))))
    if not tout:
        lignes = [l for l in lignes if int(l["analyse"].get("score", 0)) >= seuil and l["decision"] is None]
    return lignes[: profil["tri"]["taille_shortlist"]] if not tout else lignes


def afficher(lignes: list[dict]) -> None:
    print("\n3/3 Classement (les plus probables en premier)")
    print(f"{'#':>2}  {'Score':>5}  {'Verdict':12}  {'Zone':18}  Entreprise — poste")
    for i, l in enumerate(lignes, 1):
        o, a = l["offre"], l["analyse"]
        print(f"{i:>2}  {a.get('score', 0):>5}  {str(a.get('verdict', ''))[:12]:12}  {str(a.get('zone', ''))[:18]:18}  "
              f"{nom_entreprise(o, a)[:28]} — {poste(o, a)[:50]}")
    if not lignes:
        print("  Aucune offre au-dessus du seuil pour l'instant.")


def demander(question: str) -> str:
    try:
        return input(question).strip().lower()
    except EOFError:
        return "q"


def etape_finale(cache: dict, profil: dict) -> None:
    shortlist = classement(cache, profil)
    if not shortlist:
        print("\nRien à valider : aucune nouvelle offre au-dessus du seuil.")
        return
    print(f"\nÉtape finale : {len(shortlist)} offre(s) retenue(s). Je te demande avant chaque candidature.")
    for l in shortlist:
        o, a = l["offre"], l["analyse"]
        print("\n" + "─" * 70)
        print(f"{nom_entreprise(o, a)} — {poste(o, a)}")
        print(f"Lieu : {a.get('ville') or o.get('ville') or '?'}   Score : {a.get('score')}/100 ({a.get('verdict')}, moteur {a.get('moteur')})")
        print(f"Besoin de l'entreprise : {a.get('besoin_reel')}")
        if o.get("notes"):
            print(f"Mes notes : {o['notes']}")
        for r in a.get("raisons", [])[:5]:
            print(f"  • {r}")
        if o.get("url"):
            print(f"Lien : {o['url']}")
        rep = demander("Postuler à cette entreprise ? [o]ui / [n]on / [p]lus tard / [q]uitter : ")
        if rep.startswith("q"):
            break
        if rep.startswith("p") or not rep:
            continue
        if rep.startswith("n"):
            l["decision"] = {"choix": "non", "le": date.today().isoformat()}
            sauver_cache(cache)
            continue
        dossier = preparer_dossier(o, a, profil, DOSSIER_CANDID)
        ligne = maj_tableau(XLSX, o, a, "À envoyer", f"Dossier prêt : {dossier.relative_to(ICI)}")
        l["decision"] = {"choix": "oui", "le": date.today().isoformat(), "dossier": str(dossier)}
        sauver_cache(cache)
        print(f"  ✓ Lettre et e-mail prêts dans {dossier.relative_to(ICI)}/ (ligne {ligne} du tableau de suivi)")
        print("    Relis-les et complète-les avant tout envoi manuel.")

def ecrire_resume(retenues: list[dict], nb_nouvelles: int) -> None:
    """Mode automatique : résumé lisible dans data/derniere_recherche.txt (affiché par 8_recherche_auto.bat)."""
    f = ICI / "data" / "derniere_recherche.txt"
    f.parent.mkdir(exist_ok=True)
    lignes = [f"Recherche du {datetime.now():%d/%m/%Y à %H:%M} : {nb_nouvelles} nouvelle(s) offre(s) lue(s), "
              f"{len(retenues)} à regarder."]
    for l in retenues:
        o, a = l["offre"], l["analyse"]
        lignes.append(f"- {a.get('score')}/100 {a.get('verdict')} | {nom_entreprise(o, a)} | {poste(o, a)} | {o.get('url', '')}")
    f.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    (ICI / "data" / "nb_a_regarder.txt").write_text(str(len(retenues)), encoding="utf-8")


def marquer(entreprise: str, statut: str) -> None:
    statuts = {"envoyee": "Envoyée", "envoyée": "Envoyée", "relancee": "Relancée", "relancée": "Relancée",
               "entretien": "Entretien", "refus": "Refus", "acceptee": "Acceptée", "acceptée": "Acceptée",
               "abandon": "Abandon", "a envoyer": "À envoyer", "à envoyer": "À envoyer"}
    st = statuts.get(statut.lower(), statut)
    from openpyxl import load_workbook
    wb = load_workbook(XLSX)
    ws = wb["Suivi"]
    for r in range(2, ws.max_row + 1):
        if (ws.cell(row=r, column=3).value or "").strip().lower() == entreprise.strip().lower():
            ws.cell(row=r, column=13, value=st)
            if st == "Envoyée" and not ws.cell(row=r, column=14).value:
                ws.cell(row=r, column=14, value=date.today()).number_format = "DD/MM/YYYY"
            while True:
                try:
                    wb.save(XLSX)
                    break
                except PermissionError:
                    input("! Le tableau est ouvert dans Excel : ferme-le puis appuie sur Entrée…")
            print(f"✓ {entreprise} : {st} (ligne {r})")
            return
    print(f"! {entreprise} introuvable dans le tableau (colonne Entreprise).")


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commande", choices=["chercher", "ajouter", "classement", "postuler", "marquer"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--auto", action="store_true", help="ne pose aucune question")
    ns = ap.parse_args()

    profil, cache = charger_profil(), charger_cache()
    assurer_tableau()
    print("Moteur d'analyse :", "IA (Claude)" if os.getenv("ANTHROPIC_API_KEY") else "règles locales (ajoute ANTHROPIC_API_KEY pour l'IA)")

    reanalyser_si_profil_change(profil, cache)
    if ns.commande == "chercher":
        nb = analyser_nouvelles(collecter(profil), profil, cache)
        retenues = classement(cache, profil)
        afficher(retenues)
        if ns.auto:
            ecrire_resume(retenues, nb)
        else:
            etape_finale(cache, profil)
    elif ns.commande == "ajouter":
        if not ns.args:
            sys.exit("Indique un lien ou un fichier .txt")
        cible = ns.args[0]
        o = sources.depuis_url(cible) if cible.startswith("http") else sources.depuis_texte(
            Path(cible).read_text(encoding="utf-8"), Path(cible).name)
        cache.pop(o["id"], None)
        analyser_nouvelles([o], profil, cache)
        afficher([cache[o["id"]]])
        if not ns.auto:
            etape_finale(cache, profil)
    elif ns.commande == "classement":
        afficher(classement(cache, profil, tout=True))
    elif ns.commande == "postuler":
        afficher(classement(cache, profil))
        etape_finale(cache, profil)
    elif ns.commande == "marquer":
        if len(ns.args) < 2:
            sys.exit('Usage : python agent.py marquer "<Entreprise>" <statut>')
        marquer(ns.args[0], " ".join(ns.args[1:]))


if __name__ == "__main__":
    main()
