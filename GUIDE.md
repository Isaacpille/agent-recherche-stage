# Agent de recherche de stage

Un petit programme qui cherche des offres de stage autour de **ta** ville, les lit, les note selon **tes** critères
(durée, niveau, distance, compétences), te montre les meilleures, et prépare ta lettre et ton e-mail.
**Il n'envoie jamais rien sans ton accord.**

Fonctionne sous Windows avec Python. Aucune donnée n'est envoyée ailleurs que vers les sites d'offres.

---

## 1. Installation (une seule fois, 5 minutes)

1. Installe **Python** : https://www.python.org/downloads/
   Pendant l'installation, coche **« Add python.exe to PATH »**.
2. Dézippe ce dossier où tu veux (par exemple dans Documents).
3. Double-clique sur **`1_installer.bat`**.

## 2. Configurer TON profil

Double-clique sur **`0_configurer_profil.bat`** et réponds aux questions :

| Question | Exemple |
|---|---|
| Ta ville | Arras |
| Rayon autour de ta ville | 25 km |
| Rayon élargi (moins prioritaire) | 40 km |
| Autres villes possibles | Lille, Calais (avec un rayon pour chacune) |
| Télétravail | o / n |
| Diplôme, établissement, niveau | BUT Informatique 2e année, IUT…, Bac+2 |
| Début et durée du stage | 2027-04-12, 8 à 10 semaines |
| Domaine | 1 web · 2 logiciel · 3 data · 4 réseaux/cyber · 5 tes mots-clés |
| Compétences, projets | Python, SQL… / tes projets en une phrase |

Le résultat est enregistré dans **`profil.yaml`**. Tu peux relancer l'assistant quand tu veux,
ou modifier `profil.yaml` avec le Bloc-notes (par exemple pour ajouter des mots-clés de recherche).

> Il faut internet pendant la configuration : l'assistant vérifie tes villes sur l'API officielle des communes.

## 3. Brancher les sites d'offres (facultatif mais conseillé)

Sans clés, l'agent analyse seulement les offres que tu lui donnes (liens ou fichiers).
Avec les clés gratuites, il va chercher lui-même les offres :

- **France Travail** : crée un compte sur https://francetravail.io, crée une application,
  abonne-la à l'API « Offres d'emploi v2 ». Tu obtiens un *client_id* et un *client_secret*.
- **Adzuna** : https://developer.adzuna.com, inscription gratuite, tu obtiens un *app_id* et une *app_key*.

Lance **`2_configurer_cles.bat`** et colle tes clés (Entrée pour passer une clé).
Chacun doit utiliser **ses propres clés** : ne les partage pas.

## 4. Utilisation

| Fichier | À quoi il sert |
|---|---|
| `3_chercher_offres.bat` | Cherche les offres, les note, affiche les meilleures et te demande offre par offre si tu veux postuler |
| `7_interface.bat` | **Interface graphique** dans ton navigateur : liste triée, filtres, lettre et e-mail modifiables |
| `5_analyser_une_offre.bat` | Analyse une offre précise (colle son lien ou le chemin d'un fichier .txt) |
| `4_reprendre_candidatures.bat` | Reprend la validation des offres mises de côté |
| `6_mettre_a_jour_statut.bat` | Passe une candidature en Envoyée, Entretien, Refus… |

Tu peux aussi coller des liens d'offres dans **`offres/liens.txt`** (un par ligne)
ou déposer des fichiers `.txt` d'offres dans le dossier **`offres/`** : ils seront analysés à la prochaine recherche.

Le tableau **`Suivi_stages.xlsx`** se crée tout seul : statut, date d'envoi, relance prévue à 7 jours
(en rouge quand il faut relancer). Ferme-le dans Excel avant de lancer l'agent.

## Recherche automatique

Double-clique sur **`9_activer_recherche_auto.bat`** : l'agent cherche tout seul tous les jours à 9h et 18h
(quand le PC est allumé), sans rien envoyer. S'il y a des offres à regarder, une fenêtre s'affiche ;
le détail est dans `data/derniere_recherche.txt`. Pour arrêter : `9_desactiver_recherche_auto.bat`.

## 5. Comment les offres sont notées (sur 100)

- **Durée** compatible avec la tienne (30 points)
- **Niveau** demandé ≤ ton niveau Bac+N (25 points)
- **Lieu** : distance réelle entre l'offre et ta ville (20 points). Ordre : ta ville > rayon élargi > tes autres villes >
  télétravail. Une offre hors de tes zones perd des points.
- **Compétences** en commun avec ton profil (15 points)
- Bonus : gratification indiquée, démarrage le mois de ton stage (10 points)

**Éliminées d'office** (score 0, « Pas possible ») :
- stage de fin d'études, Master 2, école d'ingénieur, Bac+5, sauf si l'annonce accepte aussi ton niveau (ex. « Bac+3 à Bac+5 ») ;
- niveau demandé ≥ ton Bac+N + 2 ;
- stage de 5 mois ou plus (« jusqu'à 6 mois » n'est **pas** éliminé : un stage plus court est possible).

Si l'annonce ne dit ni le niveau ni la durée, le verdict est **« À vérifier »** : ouvre le lien avant de postuler.
Pour les offres Adzuna, l'agent lit l'annonce complète sur adzuna.fr (l'API n'en donne qu'un extrait).
Les doublons (même entreprise + même poste, ou reprise par un site relais comme Forums Talents Handicap) n'apparaissent qu'une fois.

Une **alternance** n'est jamais proposée comme stage. Les offres de support informatique pur sont classées
« Plan B » si ton domaine est le développement.

Verdicts : **Possible** (≥ 70) · **À négocier** (55-69) · **Pas possible** (< 55).
Le seuil d'affichage se règle dans `profil.yaml` (`tri: score_minimum_shortlist`).

## 6. Options

- **Analyse par IA (Claude)** : ajoute une clé API Anthropic dans `2_configurer_cles.bat`.
  L'agent comprend alors le vrai besoin de l'entreprise et rédige des lettres sur mesure. C'est payant à l'usage ;
  sans clé, tout fonctionne avec l'analyse par règles.
- **Envoi direct depuis Gmail** : renseigne ton adresse et un *mot de passe d'application* Gmail
  dans `2_configurer_cles.bat`. Sinon, l'agent ouvre ta messagerie avec le mail pré-rempli et c'est toi qui cliques sur Envoyer.
- **Ton CV** : mets-le dans ce dossier sous le nom `CV.pdf` pour qu'il soit joint aux envois directs.

## Problèmes fréquents

- *« python n'est pas reconnu »* : réinstalle Python en cochant « Add python.exe to PATH ».
- *« Pas encore de profil »* : lance `0_configurer_profil.bat`.
- *France Travail ou Adzuna : 0 offre* : vérifie tes clés (`2_configurer_cles.bat`), puis ferme et rouvre la fenêtre.
- *Le tableau est ouvert dans Excel* : ferme-le, puis réessaie.
- *Zone « Inconnue »* : l'annonce ne donne pas de ville, ou internet était coupé. Ça ne bloque rien.

Relis toujours la lettre et l'e-mail avant d'envoyer : l'agent prépare, c'est toi qui décides.
