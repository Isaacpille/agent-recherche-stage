#!/usr/bin/env python3
"""Assistant de configuration : pose quelques questions et écrit profil.yaml.

Relance-le quand tu veux changer de ville, de rayon, de dates ou de domaine.
Tu peux aussi modifier profil.yaml à la main ensuite (Bloc-notes suffit).
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

import geo

ICI = Path(__file__).parent
PROFIL = ICI / "profil.yaml"

DOMAINES = {
    "1": ("Développement web", {
        "mots_cles": ["stage développeur web", "stage développement web", "stage développeur", "stage informatique",
                      "stagiaire développeur", "stage PHP", "stage JavaScript", "stage full stack"],
        "favoriser": ["développement web", "développeur web", "site", "application", "full-stack", "fullstack",
                      "back-end", "front-end", "php", "javascript", "react", "api", "sql"],
        "eviter": ["support", "helpdesk", "hotline", "technicien de proximité", "poste de travail"]}),
    "2": ("Développement logiciel / applications", {
        "mots_cles": ["stage développeur", "stage développement logiciel", "stage informatique", "stagiaire développeur",
                      "stage Java", "stage Python", "stage C#", "stage développement application"],
        "favoriser": ["développement", "développeur", "logiciel", "application", "java", "python", "c#", ".net", "api"],
        "eviter": ["support", "helpdesk", "hotline", "technicien de proximité"]}),
    "3": ("Data / bases de données", {
        "mots_cles": ["stage data", "stage SQL", "stage base de données", "stage data analyst", "stage BI",
                      "stage Python data", "stage informatique décisionnelle", "stage informatique"],
        "favoriser": ["data", "sql", "base de données", "power bi", "tableau de bord", "python", "etl", "bi"],
        "eviter": ["support", "helpdesk", "hotline"]}),
    "4": ("Réseaux / systèmes / cybersécurité", {
        "mots_cles": ["stage réseau", "stage système", "stage administrateur systèmes", "stage cybersécurité",
                      "stage informatique", "stage infrastructure", "stage technicien informatique", "stage DevOps"],
        "favoriser": ["réseau", "système", "linux", "windows server", "cybersécurité", "sécurité", "infrastructure",
                      "cloud", "virtualisation", "devops"],
        "eviter": ["commercial", "vente"]}),
}


def q(question: str, defaut: str = "") -> str:
    suffixe = f" [{defaut}]" if defaut else ""
    try:
        rep = input(f"{question}{suffixe} : ").strip()
    except EOFError:
        rep = ""
    return rep or defaut


def oui(question: str, defaut: bool = True) -> bool:
    return q(question + " (o/n)", "o" if defaut else "n").lower().startswith("o")


def liste(texte: str) -> list[str]:
    return [x.strip() for x in texte.split(",") if x.strip()]


def entier(question: str, defaut: int) -> int:
    while True:
        try:
            return int(q(question, str(defaut)))
        except ValueError:
            print("  → un nombre, s'il te plaît.")


def ville(question: str, defaut: str = "") -> dict:
    while True:
        nom = q(question, defaut)
        c = geo.coordonnees(nom)
        if c:
            print(f"  ✓ {c['nom']} ({c['dep']})")
            return c
        print("  ! Ville introuvable (vérifie l'orthographe, ou ta connexion internet). Exemple : Douai, Lille, Saint-Omer")


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ancien = yaml.safe_load(PROFIL.read_text(encoding="utf-8")) if PROFIL.exists() else {}
    a_id, a_f, a_st = ancien.get("identite", {}), ancien.get("formation", {}), ancien.get("stage", {})
    a_r = ancien.get("recherche", {})

    print("=== Configuration de ton agent de recherche de stage ===")
    print("Appuie sur Entrée pour garder la valeur entre crochets.\n")

    print("— Toi")
    identite = {
        "prenom": q("Prénom", a_id.get("prenom", "")),
        "nom": q("Nom", a_id.get("nom", "")),
        "email": q("E-mail", a_id.get("email", "")),
        "telephone": q("Téléphone", a_id.get("telephone", "")),
        "lien_projets": q("Lien portfolio / GitHub (facultatif)", a_id.get("lien_projets", "")),
        "genre": "f" if q("Lettres au masculin ou au féminin ? (m/f)", a_id.get("genre", "m")).lower().startswith("f") else "m",
    }

    print("\n— Où chercher")
    base = ville("Ta ville (celle d'où tu pars le matin)", (a_r.get("ville") or {}).get("nom", ""))
    rayon = entier("Rayon autour de ta ville, en km", int(a_r.get("rayon_km", 25)))
    large = entier("Rayon élargi (un peu moins prioritaire), en km", int(a_r.get("rayon_elargi_km", round(rayon * 1.5))))
    autres = []
    defaut_autres = ", ".join(v["nom"] for v in a_r.get("autres_villes") or [])
    noms = liste(q("Autres villes possibles (ex. : Lille, Calais), séparées par des virgules, ou vide", defaut_autres))
    for n in noms:
        c = geo.coordonnees(n)
        if not c:
            print(f"  ! {n} introuvable, ignorée")
            continue
        rv = entier(f"  Rayon autour de {c['nom']}, en km", 15)
        autres.append({**c, "rayon_km": rv, "poids": 65})
        print(f"  ✓ {c['nom']} ({c['dep']}), {rv} km")
    teletravail = oui("Le télétravail t'intéresse aussi ?", a_r.get("teletravail", True))

    print("\n— Ta formation")
    formation = {
        "diplome": q("Diplôme en cours (ex. : BUT Informatique 2e année)", a_f.get("diplome", "")),
        "parcours": q("Parcours / spécialité (facultatif)", a_f.get("parcours", "")),
        "etablissement": q("Établissement (ex. : IUT du Littoral Côte d'Opale)", a_f.get("etablissement", "")),
        "niveau_bac_plus": entier("Ton niveau pendant le stage : Bac+ combien ? (2 pour un BUT2/BTS2)", int(a_f.get("niveau_bac_plus", 2))),
    }

    print("\n— Ton stage")
    stage = {
        "debut": q("Date de début (AAAA-MM-JJ)", str(a_st.get("debut", "2027-04-12"))),
        "duree_semaines_min": entier("Durée minimum, en semaines", int(a_st.get("duree_semaines_min", 8))),
        "duree_semaines_max": entier("Durée maximum, en semaines", int(a_st.get("duree_semaines_max", 10))),
    }

    print("\n— Ton domaine")
    for k, (nom, _) in DOMAINES.items():
        print(f"  {k}. {nom}")
    print("  5. Autre (tu donnes tes propres mots-clés)")
    choix = q("Ton choix", "1")
    if choix in DOMAINES:
        domaine_nom, d = DOMAINES[choix]
        mots, favoriser, eviter = d["mots_cles"], d["favoriser"], d["eviter"]
    else:
        domaine_nom = "Personnalisé"
        mots = liste(q("Mots-clés de recherche, séparés par des virgules (ex. : stage développeur, stage SQL)", "stage informatique"))
        favoriser = liste(q("Mots qui rendent une offre plus intéressante", ", ".join(mots)))
        eviter = liste(q("Mots qui rendent une offre moins intéressante (facultatif)", ""))

    print("\n— Tes compétences (séparées par des virgules)")
    a_c = ancien.get("competences", {})
    competences = {
        "langages": liste(q("Langages (ex. : Python, SQL, HTML, CSS, JavaScript, PHP, Java)", ", ".join(a_c.get("langages") or []))),
        "frameworks": liste(q("Frameworks / CMS (ex. : WordPress, React, Symfony)", ", ".join(a_c.get("frameworks") or []))),
        "outils": liste(q("Outils (ex. : Git, Linux, Docker)", ", ".join(a_c.get("outils") or []))),
        "bdd": liste(q("Bases de données (ex. : PostgreSQL, MySQL)", ", ".join(a_c.get("bdd") or []))),
        "soft_skills": a_c.get("soft_skills") or ["travail d'équipe", "rigueur", "curiosité", "autonomie"],
    }

    print("\n— Tes projets (un par ligne, Entrée sur une ligne vide pour finir)")
    projets = []
    for i in range(1, 6):
        p = q(f"Projet {i}", (ancien.get("projets") or [""] * 5)[i - 1] if i <= len(ancien.get("projets") or []) else "")
        if not p:
            break
        projets.append(p)

    prio = liste(q("Entreprises prioritaires (facultatif, séparées par des virgules)", ", ".join(ancien.get("entreprises_prioritaires") or [])))

    deps = sorted({base["dep"], *[v["dep"] for v in autres]})
    profil = {
        "identite": identite,
        "formation": formation,
        "stage": stage,
        "recherche": {
            "ville": base, "rayon_km": rayon, "rayon_elargi_km": large, "autres_villes": autres,
            "teletravail": teletravail, "domaine": domaine_nom, "mots_cles": mots, "departements": deps,
        },
        "metier_cible": {"favoriser": favoriser, "eviter": eviter},
        "entreprises_prioritaires": prio,
        "competences": competences,
        "projets": projets,
        "tri": ancien.get("tri") or {"score_minimum_shortlist": 55, "taille_shortlist": 10},
    }
    entete = ("# Ton profil : généré par 0_configurer_profil.bat.\n"
              "# Tu peux le modifier ici (Bloc-notes) ou relancer l'assistant.\n\n")
    PROFIL.write_text(entete + yaml.safe_dump(profil, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    print(f"\n✓ Profil enregistré dans {PROFIL.name}.")
    print(f"  Recherche : {len(mots)} mots-clés, départements {', '.join(deps)}, "
          f"{base['nom']} ≤ {rayon} km" + (f", + {', '.join(v['nom'] for v in autres)}" if autres else "") + ".")
    print("  Étape suivante : 2_configurer_cles.bat (facultatif) puis 3_chercher_offres.bat")


if __name__ == "__main__":
    main()
