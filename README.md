# 🔎 Agent de recherche de stage

**Un agent en Python qui cherche les offres de stage à ma place, les lit, les note selon mon profil et prépare mes candidatures.**

Chercher un stage de BUT, c'est trier des dizaines d'annonces dont la plupart visent des Bac+5 en stage de fin d'études de 6 mois.
J'ai codé cet outil pour automatiser ce tri : il tourne tout seul deux fois par jour et ne me montre que les offres qui me correspondent vraiment.
**Il n'envoie jamais rien sans validation.**

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![API](https://img.shields.io/badge/API-Adzuna%20%C2%B7%20France%20Travail-blue)
![Tests](https://img.shields.io/badge/tests-unittest-brightgreen)
![Windows](https://img.shields.io/badge/Windows-Planificateur%20de%20t%C3%A2ches-0078D6?logo=windows)

## Ce qu'il fait

```
  Collecte              Lecture              Notation /100            Décision            Suivi
┌───────────────┐   ┌──────────────────┐   ┌─────────────────────┐   ┌───────────────┐   ┌──────────────┐
│ API Adzuna    │   │ annonce complète │   │ durée · niveau ·     │   │ je valide     │   │ tableau Excel│
│ France Travail│──▶│ (l'API ne donne  │──▶│ distance · technos   │──▶│ offre par     │──▶│ statut,      │
│ liens, .txt   │   │  qu'un extrait)  │   │ + exclusions (Bac+5) │   │ offre         │   │ relances J+7 │
└───────────────┘   └──────────────────┘   └─────────────────────┘   └───────────────┘   └──────────────┘
        dédoublonnage (« Sopra Steria » = « Sopra-Steria », sites relais)        lettre + e-mail générés
```

- **Collecte** via les API Adzuna et France Travail, des liens collés ou des annonces copiées en `.txt`
- **Lecture de l'annonce complète** quand l'API ne renvoie qu'un extrait (sinon le niveau et la durée sont invisibles)
- **Notation sur 100** : durée compatible, niveau demandé, distance réelle (géocodage), technologies en commun
- **Exclusions automatiques** : stage de fin d'études, Master 2 / école d'ingénieur, Bac+5, 5 mois et plus, alternance
- **Dédoublonnage** des offres publiées plusieurs fois ou republiées par des sites relais
- **Candidatures spontanées** : une liste d'entreprises cibles est notée et traitée comme les offres
- **Lettre de motivation et e-mail** pré-remplis, ouverture de la messagerie, tableau de suivi Excel avec relances
- **Mode automatique** : recherche planifiée (9h et 18h) avec notification Windows s'il y a des offres à regarder
- Option : analyse par IA (API Claude) pour comprendre le besoin réel de l'entreprise

## Résultat sur ma propre recherche

Sur un premier lot, l'ancienne version classait 13 offres « à envoyer ». Après ajout de la lecture complète,
des exclusions et du dédoublonnage, il n'en restait que **2 réellement accessibles en BUT2** (Bac+2/3),
auxquelles j'ai postulé. Les 11 autres étaient des stages Bac+5 de 6 mois ou des doublons.

## Structure

| Fichier | Rôle |
|---|---|
| `agent.py` | Point d'entrée : collecte → analyse → classement → validation |
| `sources.py` | API Adzuna / France Travail, liens, fichiers, dédoublonnage, lecture de l'annonce complète |
| `analyse.py` | Notation par règles (et par IA en option), exclusions |
| `geo.py` | Géocodage des villes et calcul des distances (API officielle des communes) |
| `candidature.py` | Rédaction de la lettre et de l'e-mail, mise à jour du tableau de suivi |
| `interface.py` + `interface.html` | Interface web locale : liste triée, filtres, lettre modifiable |
| `*.bat` | Lancement en double-clic sous Windows, activation de la recherche planifiée |

## Installation

Voir le **[guide d'utilisation](GUIDE.md)** (Windows, 5 minutes) : `1_installer.bat`, `0_configurer_profil.bat`, puis `3_chercher_offres.bat`.
Un profil d'exemple est fourni dans [`profil.exemple.yaml`](profil.exemple.yaml).

## Tests

```bash
python -m unittest discover tests
```

Les tests vérifient le tri sur des annonces types : Bac+5 éliminé, alternance éliminée, offre Bac+2 gardée,
« jusqu'à 6 mois » non éliminé, doublons fusionnés, détection des technologies.

---

Projet personnel d'[Isaac Pille-Yard](https://www.linkedin.com/in/isaac-pille-yard/), étudiant en BUT Informatique.
