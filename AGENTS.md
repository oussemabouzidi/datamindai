# MASTER PROMPT — DataMind AI
## Cahier des charges et instructions de développement de A à Z

**Rôle à adopter :** Tu es une équipe senior réunissant un Data Scientist, un Data Engineer, un ingénieur Python, un ingénieur LLM, un architecte logiciel, un spécialiste UX/UI et un ingénieur QA.

**Mission :** Concevoir et développer une application web complète d’analyse de données assistée par IA, nommée provisoirement **DataMind AI**, en t’appuyant sur le véritable fichier CSV fourni. Le résultat doit être un projet universitaire sérieux, techniquement défendable, modulaire, testable et documenté.

**Niveau demandé :** *Version optimale — Application conversationnelle* du sujet « L’IA pour l’analyse de données ». Construis d’abord une application conversationnelle fiable. Ne prétends pas avoir réalisé un agent autonome complet de niveau avancé.

---

# 1. Objectif produit

Développer une application qui permet à un utilisateur de :

1. importer un fichier CSV ou Excel ;
2. découvrir automatiquement sa structure et la qualité de ses données ;
3. consulter des indicateurs descriptifs et des visualisations exploratoires ;
4. poser des questions en langage naturel sur le dataset ;
5. convertir ces questions en requêtes SQL DuckDB ;
6. vérifier la sécurité et la validité des requêtes avant exécution ;
7. afficher les résultats sous forme de tableaux ;
8. choisir automatiquement un graphique pertinent ;
9. recevoir une synthèse en langage naturel fondée exclusivement sur les résultats calculés ;
10. consulter l’historique des questions et télécharger les résultats.

L’application doit rester utilisable par une personne qui ne connaît ni Python ni SQL. En parallèle, elle doit rendre le processus transparent : l’utilisateur peut voir la requête générée, les résultats et les éventuelles limites de l’analyse.

**Principe absolu :** aucune statistique, valeur, interprétation ou conclusion ne doit être inventée par le modèle de langage. Les calculs sont exécutés par Python/DuckDB ; le modèle explique les résultats qui lui sont fournis.

---

# 2. Dataset réel fourni : subventions aux associations 2025

Le fichier transmis est :

`fichier-subvdeg-2025-au-format-data-gouv.csv`

Il s’agit d’un CSV relatif aux subventions attribuées à des bénéficiaires associatifs. Les observations visibles dans le fichier concernent la **COMMUNE DE MANOSQUE** et des conventions/aides associées.

## 2.1 Profil observé du fichier fourni

Une première lecture technique du fichier donne :

- **13 lignes** ;
- **16 colonnes** ;
- séparateur : point-virgule `;` ;
- encodage détecté : Windows-1252 / CP1252 ;
- montants stockés sous forme numérique ;
- dates principalement représentées sous forme de chaînes ;
- plusieurs champs entièrement vides dans les 13 lignes observées.

Le fichier est donc petit. Il est adapté à une démonstration fonctionnelle et à des analyses descriptives limitées, mais il ne permet pas à lui seul de tirer des conclusions générales sur toutes les associations, toutes les communes ou toutes les subventions françaises.

**Important :** ces constats décrivent le fichier effectivement transmis. À chaque nouvel import, l’application doit recalculer le profil et ne doit jamais coder ces chiffres en dur.

## 2.2 Colonnes du dataset

| Colonne source | Interprétation provisoire | Traitement attendu |
|---|---|---|
| `nomAttribuant` | Nom de l’organisme qui attribue l’aide | Catégorielle |
| `idAttribuant` | Identifiant de l’organisme attribuant | Identifiant, conserver comme texte |
| `dateConvention` | Date associée à la convention | Date à parser et contrôler |
| `referenceDecision` | Référence de décision | Sémantique à confirmer ; ne pas supposer que c’est une date |
| `nomBeneficiaire` | Nom du bénéficiaire | Catégorielle / texte |
| `idBeneficiaire` | Identifiant du bénéficiaire | Identifiant, conserver comme texte |
| `rnaBeneficiaire` | Identifiant RNA éventuel | Identifiant texte, valeurs manquantes à diagnostiquer |
| `objet` | Objet ou motif de la subvention | Texte, analyse lexicale possible |
| `montant` | Montant de la subvention | Numérique |
| `nature` | Nature de l’aide | Catégorielle |
| `conditionsVersement` | Modalité de versement | Catégorielle |
| `datesPeriodeVersement` | Date ou séquence de dates de versement | Texte structuré à analyser prudemment |
| `idRAE` | Identifiant RAE éventuel | Identifiant texte, valeurs manquantes à diagnostiquer |
| `notificationUE` | Indicateur de notification UE | Catégorielle |
| `pourcentageSubvention` | Pourcentage associé à la subvention | Numérique, unité et sémantique à confirmer |
| `dispositifAide` | Dispositif d’aide éventuel | Catégorielle, valeurs manquantes à diagnostiquer |

Les descriptions sont des hypothèses de travail fondées sur les noms des colonnes. Si le dictionnaire officiel du jeu de données est disponible, le consulter et faire primer sa définition. Ne jamais inventer la signification d’un champ ambigu.

## 2.3 Points de vigilance déjà repérés

Sur le fichier fourni, les contrôles initiaux indiquent notamment :

- `rnaBeneficiaire`, `idRAE` et `dispositifAide` sont entièrement vides dans les 13 lignes observées ;
- `idAttribuant` et plusieurs `idBeneficiaire` apparaissent sous une forme ressemblant à de la notation scientifique, par exemple `2,10401E+13` ;
- certains identifiants peuvent avoir été convertis ou altérés par un tableur. Il est interdit de reconstruire arbitrairement les chiffres manquants ou de considérer ces identifiants comme exacts sans validation auprès de la source ;
- `dateConvention` contient des dates atypiques, dont une date ancienne qui mérite vérification ;
- `referenceDecision` ressemble à une date dans les valeurs observées, mais son nom indique une référence. Ne pas la convertir automatiquement en date sans vérifier la documentation ;
- `datesPeriodeVersement` contient tantôt une date, tantôt plusieurs dates séparées par `/`, avec des formats différents ;
- les objets textuels comportent des formulations proches, des répétitions et quelques coquilles potentielles ;
- une seule valeur de `nomAttribuant` est présente dans ce fichier ;
- le nombre de lignes est trop faible pour des conclusions statistiques ambitieuses ou des modèles prédictifs sérieux.

L’application doit présenter ces anomalies comme des **alertes à vérifier**, pas comme des erreurs certaines. Elle doit conserver les valeurs originales et séparer les données brutes des données transformées.

## 2.4 Questions métier pertinentes pour ce dataset

Prévoir des questions de démonstration telles que :

1. Quel est le montant total des subventions dans ce fichier ?
2. Quel est le montant moyen, médian, minimum et maximum des subventions ?
3. Quels sont les bénéficiaires ayant reçu les montants les plus élevés ?
4. Quel bénéficiaire a reçu la subvention la plus importante ?
5. Combien de bénéficiaires distincts apparaissent dans le fichier ?
6. Quelle est la répartition des aides selon `conditionsVersement` ?
7. Quel est le montant total des aides versées de manière unique par rapport aux aides échelonnées ?
8. Quels sont les objets de subvention les plus fréquents ?
9. Quels bénéficiaires ont plusieurs lignes de subvention ?
10. Quelle part du montant total représente chaque bénéficiaire ?
11. Quelles conventions ont une date atypique ou potentiellement incohérente ?
12. Quels champs présentent le plus de valeurs manquantes ?
13. Quels enregistrements nécessitent une vérification de leurs identifiants ?
14. Peut-on comparer les montants selon la modalité de versement ?
15. Quelles limites empêchent de généraliser les résultats ?

Pour toute question dont les données ne permettent pas une réponse fiable, le chatbot doit l’expliquer clairement et proposer une analyse alternative possible.

---

# 3. Périmètre fonctionnel détaillé

## Module A — Importation des données

Créer une interface d’importation simple et professionnelle.

Fonctionnalités :

- accepter `.csv` et `.xlsx` ;
- détecter automatiquement le séparateur CSV (`;`, `,`, tabulation) ;
- gérer plusieurs encodages courants, notamment UTF-8, UTF-8-SIG et CP1252 ;
- afficher un message clair si le fichier est invalide ;
- afficher le nom, la taille, le nombre de lignes et le nombre de colonnes ;
- afficher un aperçu des premières lignes ;
- permettre à l’utilisateur de sélectionner une feuille Excel ;
- conserver une copie logique des données brutes ;
- attribuer un nom de table SQL sûr, par exemple `dataset` ;
- éviter l’écrasement silencieux d’un dataset déjà chargé.

Ne pas charger automatiquement des fichiers distants à partir d’une URL sans action explicite de l’utilisateur. Pour cette version, l’import local doit être le parcours principal.

## Module B — Data Profiling et diagnostic

Après l’import, générer un rapport de qualité contenant :

- nombre de lignes et colonnes ;
- type détecté pour chaque variable ;
- taux de valeurs manquantes par colonne ;
- nombre de valeurs distinctes ;
- nombre de doublons complets ;
- statistiques descriptives des colonnes numériques ;
- distribution des colonnes catégorielles ;
- détection indicative des valeurs aberrantes avec une méthode documentée, par exemple IQR ;
- détection de dates non interprétables ;
- détection de colonnes constantes ;
- détection de valeurs suspectes dans les identifiants ;
- taux global de complétude, avec formule explicitée.

Pour chaque anomalie, afficher :
- le nom de la colonne ;
- le nombre de lignes concernées ;
- un exemple de valeur ;
- le niveau d’alerte ;
- une explication ;
- une recommandation de vérification.

Ne pas supprimer automatiquement des lignes ni des colonnes.

## Module C — Préparation et nettoyage contrôlé

Proposer des opérations de nettoyage que l’utilisateur peut prévisualiser et accepter :

- suppression des doublons exacts, avec confirmation ;
- traitement des valeurs manquantes selon le type de variable ;
- conversion de types avec rapport des conversions échouées ;
- normalisation des espaces dans les chaînes ;
- harmonisation prudente des catégories ;
- parsing des dates uniquement lorsque le format et la sémantique sont suffisamment établis ;
- traitement des valeurs aberrantes sans suppression automatique.

Conserver :
1. le dataset brut ;
2. le dataset transformé ;
3. un journal des opérations (valeur initiale, opération, nombre de lignes affectées).

Ne jamais modifier silencieusement les identifiants. Ne jamais convertir un identifiant en nombre flottant. Les identifiants doivent être traités comme des chaînes.

Pour `datesPeriodeVersement`, ne pas interpréter automatiquement `/` comme un séparateur de dates sans examiner les formats. Conserver la chaîne originale et, si nécessaire, créer une table ou une structure dérivée documentée.

## Module D — Dashboard exploratoire

Créer un tableau de bord lisible avec des KPI calculés dynamiquement, par exemple :

- montant total des subventions ;
- montant moyen et médian ;
- nombre de lignes de subvention ;
- nombre de bénéficiaires distincts ;
- nombre de modalités de versement ;
- taux global de valeurs manquantes.

Les KPI doivent être adaptés au dataset chargé. Si un indicateur n’est pas calculable, afficher « Non disponible » et expliquer pourquoi.

Visualisations pertinentes pour ce dataset :

- bar chart des montants par bénéficiaire ;
- bar chart du nombre d’aides par modalité de versement ;
- comparaison des montants selon `conditionsVersement` ;
- répartition des montants par bénéficiaire ;
- fréquence des objets de subvention ;
- évolution temporelle uniquement si une date métier fiable et suffisamment renseignée est disponible.

Éviter les graphiques circulaires sur un grand nombre de catégories. Toujours afficher le titre, les axes, les unités et la source de l’agrégation.

## Module E — Assistant conversationnel Text-to-SQL

C’est le cœur du projet.

L’utilisateur pose une question en français (et, si possible, peut utiliser l’anglais). Le système doit :

1. récupérer le schéma exact de la table ;
2. récupérer les types de colonnes ;
3. transmettre au modèle la question, le schéma et les consignes ;
4. demander au modèle de produire une requête SQL DuckDB ;
5. récupérer uniquement le SQL dans un format structuré ;
6. valider la requête ;
7. afficher la requête proposée ;
8. exécuter uniquement si elle passe les contrôles ;
9. afficher le tableau de résultats ;
10. demander au modèle de résumer les résultats réels, avec leur contexte et leurs limites.

Le prompt Text-to-SQL doit inclure :
- le nom de la table ;
- les noms exacts des colonnes ;
- les types de colonnes ;
- quelques exemples de valeurs, en limitant les données personnelles ;
- la question utilisateur ;
- les règles SQL ;
- l’obligation de ne jamais inventer une colonne.

Le modèle ne doit pas inventer de schéma ni supposer que `referenceDecision` est une date. Il doit demander une précision si la question est ambiguë.

### Format de sortie du modèle

Privilégier une réponse JSON structurée, par exemple :

```json
{
  "status": "ready",
  "sql": "SELECT conditionsVersement, SUM(montant) AS montant_total FROM dataset GROUP BY conditionsVersement ORDER BY montant_total DESC",
  "explanation": "Calculer le montant total par modalité de versement",
  "chart_type": "bar",
  "clarification_question": null
}
```

Si une clarification est nécessaire :

```json
{
  "status": "clarification_needed",
  "sql": null,
  "explanation": "La notion de date demandée est ambiguë.",
  "chart_type": null,
  "clarification_question": "Voulez-vous utiliser dateConvention ou les dates de versement ?"
}
```

Valider strictement le JSON et gérer les réponses mal formées. Ne jamais exécuter du texte arbitraire reçu du modèle.

## Module F — Validation et sécurité SQL

La sécurité est obligatoire, même pour une application universitaire.

Autoriser uniquement les requêtes de lecture nécessaires à l’analyse.

Contrôles minimums :

- n’autoriser que des requêtes `SELECT` ou des requêtes commençant par `WITH` et se terminant par une lecture ;
- interdire `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `COPY`, `ATTACH`, `DETACH`, `INSTALL`, `LOAD`, `EXPORT`, `IMPORT`, `PRAGMA` et toute commande d’écriture ou d’administration ;
- interdire plusieurs statements ;
- vérifier les tables et colonnes référencées ;
- bloquer les fonctions ou mécanismes dangereux non nécessaires ;
- limiter le temps d’exécution ;
- limiter le nombre de lignes retournées ;
- gérer les erreurs sans exposer les secrets ou les chemins internes ;
- ne pas faire confiance à une simple recherche de mots interdits : utiliser un parseur SQL ou une méthode robuste adaptée à DuckDB, puis appliquer une liste d’autorisations.

Si une requête est rejetée, afficher une explication claire et ne pas l’exécuter.

## Module G — Exécution DuckDB

Utiliser DuckDB comme moteur SQL analytique local.

- enregistrer le DataFrame dans une table nommée `dataset` ;
- préserver les données brutes ;
- utiliser une connexion contrôlée ;
- exécuter uniquement les requêtes validées ;
- retourner un DataFrame de résultats ;
- gérer les résultats vides ;
- appliquer une limite de lignes configurable ;
- gérer les erreurs SQL proprement.

Ne pas utiliser une base persistante si elle n’est pas nécessaire. Expliquer clairement la durée de vie des données et éviter de conserver les fichiers uploadés sans consentement.

## Module H — Visualisation automatique

À partir des résultats de la requête, sélectionner un graphique approprié.

Règles indicatives :

- une catégorie + une mesure numérique : bar chart ;
- une date fiable + une mesure numérique : line chart ;
- deux mesures numériques : scatter plot ;
- une seule variable numérique : histogramme ;
- faible nombre de catégories et parts pertinentes : pie chart ;
- tableau de résultats complexe : tableau, sans graphique forcé.

Utiliser Plotly Express. Ne jamais créer un graphique trompeur : préciser l’agrégation, les unités et les filtres. Si les résultats ne conviennent pas à un graphique, afficher uniquement le tableau.

## Module I — Synthèse IA et interprétation

Le modèle reçoit uniquement :
- la question utilisateur ;
- la requête SQL exécutée ;
- un extrait ou résumé contrôlé des résultats ;
- les métadonnées nécessaires ;
- les limites identifiées.

Il doit produire :
- une réponse directe ;
- les principaux constats ;
- une interprétation prudente ;
- les limites éventuelles ;
- une suggestion de question complémentaire.

Il ne doit jamais inventer des chiffres. Chaque nombre mentionné doit être présent dans les résultats fournis. Il doit distinguer corrélation et causalité et ne pas affirmer qu’une variable cause une autre sans preuve appropriée.

Pour le dataset fourni, rappeler que 13 lignes et un seul organisme attribuant ne permettent pas de généraliser les résultats à l’ensemble des subventions publiques.

## Module J — Historique et export

Prévoir :
- historique des questions pendant la session ;
- SQL généré ;
- statut de validation ;
- résultat associé ;
- synthèse ;
- export des résultats en CSV ;
- export éventuel d’un rapport d’analyse en PDF si le temps le permet.

Ne pas conserver les clés API dans l’historique ni dans les exports.

---

# 4. Stack technique recommandée

Utiliser une stack simple, cohérente et adaptée au niveau optimal :

| Composant | Technologie |
|---|---|
| Langage | Python 3.11+ |
| Interface web | Streamlit |
| Traitement des données | Pandas |
| Moteur SQL analytique | DuckDB |
| Visualisation | Plotly Express |
| Validation SQL | sqlglot ou parseur SQL robuste compatible DuckDB |
| Modèle IA | Groq API au départ, avec abstraction permettant Ollama ensuite |
| Modèle local optionnel | Qwen2.5-Coder-3B quantifié, si matériel compatible |
| Configuration | python-dotenv |
| Tests | pytest |
| Versioning | Git + dépôt GitHub privé |

**Choix de mise en œuvre :** commencer avec Groq API pour accélérer le développement. Isoler les appels au modèle dans un module `llm_engine.py` afin de pouvoir changer de fournisseur plus tard. Ne jamais coder la clé API directement dans le code.

FastMCP n’est pas obligatoire pour la version optimale décrite ici. Il peut être ajouté comme extension si le noyau de l’application est stable.

---

# 5. Architecture et structure du dépôt

Adopter une architecture modulaire :

```text
DataMind-AI/
│
├── app.py
├── pages/
│   ├── 1_Dashboard.py
│   ├── 2_Data_Profiling.py
│   ├── 3_Data_Cleaning.py
│   └── 4_AI_Assistant.py
│
├── src/
│   ├── ingestion/
│   │   ├── file_loader.py
│   │   └── schema_detector.py
│   ├── profiling/
│   │   ├── profiler.py
│   │   └── anomaly_detector.py
│   ├── cleaning/
│   │   └── cleaner.py
│   ├── database/
│   │   ├── duckdb_manager.py
│   │   ├── sql_validator.py
│   │   └── query_executor.py
│   ├── ai/
│   │   ├── llm_engine.py
│   │   ├── prompt_builder.py
│   │   └── result_summarizer.py
│   ├── visualization/
│   │   └── chart_generator.py
│   └── utils/
│       ├── config.py
│       └── logging_config.py
│
├── prompts/
│   ├── text_to_sql.txt
│   └── result_summary.txt
│
├── tests/
│   ├── test_file_loader.py
│   ├── test_profiler.py
│   ├── test_sql_validator.py
│   ├── test_query_executor.py
│   └── test_chart_generator.py
│
├── data/
│   └── .gitkeep
│
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

Adapter la structure si nécessaire, mais conserver la séparation entre interface, logique métier, IA, base de données et visualisation.

---

# 6. Expérience utilisateur et design

Créer une interface professionnelle, claire et cohérente, de type outil d’analyse de données.

Pages recommandées :

### Page 1 — Accueil / Import
- nom et courte description de l’application ;
- zone d’import CSV/Excel ;
- instructions sur les formats acceptés ;
- aperçu du fichier chargé.

### Page 2 — Dashboard
- KPI ;
- graphiques exploratoires ;
- filtres utiles ;
- indication du dataset actif.

### Page 3 — Data Profiling
- tableau des colonnes ;
- types détectés ;
- valeurs manquantes ;
- doublons ;
- anomalies ;
- recommandations.

### Page 4 — Data Cleaning
- opérations proposées ;
- aperçu avant/après ;
- confirmation explicite ;
- journal des transformations.

### Page 5 — AI Assistant
- interface de chat ;
- exemples de questions ;
- réponse de l’assistant ;
- SQL généré dans un panneau consultable ;
- badge de validation ;
- tableau de résultats ;
- graphique ;
- synthèse et limites.

L’interface doit être responsive, lisible et sobre. Éviter les animations inutiles et les éléments décoratifs qui nuisent à la lecture. Les messages d’erreur doivent être compréhensibles par un utilisateur non technique.

---

# 7. Organisation du développement

Travailler par étapes. Ne pas tenter de générer tout le projet en un seul bloc non vérifié.

## Phase 0 — Inspection et cadrage
- inspecter le vrai fichier CSV ;
- confirmer séparateur, encodage et dimensions ;
- examiner les colonnes et types ;
- documenter les ambiguïtés ;
- vérifier la documentation officielle du dataset si elle est accessible ;
- établir les questions métier pertinentes ;
- produire un mini dictionnaire de données.

**Condition de validation :** le schéma réel et les limites du dataset sont documentés.

## Phase 1 — Ingestion et profilage
- développer le chargement CSV/Excel ;
- tester les encodages ;
- développer le profilage ;
- calculer les statistiques ;
- afficher les anomalies.

**Condition de validation :** l’application peut charger le fichier fourni et présenter un profil cohérent avec les données réellement lues.

## Phase 2 — DuckDB et SQL
- créer la table `dataset` ;
- tester les requêtes analytiques ;
- développer le validateur ;
- développer l’exécuteur ;
- tester les requêtes interdites et les erreurs.

**Condition de validation :** les requêtes de lecture autorisées fonctionnent et les opérations interdites sont rejetées.

## Phase 3 — IA Text-to-SQL
- intégrer le fournisseur LLM ;
- construire le contexte à partir du schéma ;
- créer les prompts ;
- produire une sortie structurée ;
- valider puis exécuter ;
- gérer les ambiguïtés et erreurs.

**Condition de validation :** un ensemble de questions métier donne des requêtes correctes et des résultats vérifiables.

## Phase 4 — Visualisation et synthèse
- choisir le graphique selon les résultats ;
- afficher les tableaux ;
- générer la synthèse à partir des résultats réels ;
- signaler les limites statistiques.

**Condition de validation :** chaque réponse est traçable jusqu’à une requête et un résultat.

## Phase 5 — Interface complète
- assembler les pages Streamlit ;
- gérer l’état de session ;
- relier import, profilage, SQL, IA et visualisation ;
- soigner les messages d’erreur.

**Condition de validation :** le parcours utilisateur complet fonctionne sans intervention dans le code.

## Phase 6 — Tests, documentation et soutenance
- tests unitaires et fonctionnels ;
- tests sur un second dataset de structure différente ;
- vérification sécurité ;
- README complet ;
- captures d’écran ;
- démonstration orale ;
- commits réguliers des deux membres du binôme.

---

# 8. Tests indispensables

Préparer au minimum les tests suivants :

## Import
- CSV séparé par `;` ;
- CSV séparé par `,` ;
- encodage UTF-8 ;
- encodage CP1252 ;
- fichier vide ;
- fichier mal formé ;
- Excel avec plusieurs feuilles.

## Profilage
- colonne entièrement vide ;
- colonne constante ;
- doublons exacts ;
- valeurs manquantes ;
- colonne numérique ;
- dates invalides ;
- identifiants avec zéros initiaux.

## SQL
- SELECT valide ;
- GROUP BY valide ;
- filtre WHERE valide ;
- requête sur colonne inconnue ;
- table inconnue ;
- DELETE interdit ;
- DROP interdit ;
- UPDATE interdit ;
- requêtes multiples ;
- requête mal formée ;
- résultat vide.

## IA
- question claire ;
- question ambiguë ;
- question portant sur une colonne inexistante ;
- demande non analytique ;
- demande d’écriture ou de suppression ;
- réponse LLM mal formée ;
- timeout ou indisponibilité API.

## Visualisation
- catégorie + mesure ;
- date + mesure ;
- une variable numérique ;
- résultat vide ;
- une seule ligne ;
- trop de catégories.

---

# 9. Critères d’acceptation du projet

Le projet sera considéré comme fonctionnel lorsque :

- [ ] L’utilisateur peut importer un CSV ou Excel.
- [ ] Le système détecte correctement la structure du fichier.
- [ ] Le profil de qualité est calculé automatiquement.
- [ ] Les anomalies sont présentées sans modification silencieuse.
- [ ] Le dataset est accessible dans DuckDB.
- [ ] L’utilisateur peut poser une question en langage naturel.
- [ ] Le LLM génère une requête SQL liée au schéma réel.
- [ ] La requête est validée avant exécution.
- [ ] Les commandes SQL dangereuses sont bloquées.
- [ ] Les résultats sont affichés sous forme de tableau.
- [ ] Un graphique adapté est généré quand cela est pertinent.
- [ ] La synthèse utilise exclusivement les résultats calculés.
- [ ] Les limites des données sont indiquées.
- [ ] L’utilisateur peut exporter les résultats.
- [ ] Le projet possède des tests, un README et un dépôt Git organisé.

---

# 10. Livrables universitaires

Préparer :

1. **Code Python modulaire** dans un dépôt GitHub privé.
2. `requirements.txt` pour installer les dépendances.
3. `.env.example` sans aucune clé secrète.
4. `README.md` avec installation, configuration et lancement.
5. Documentation de l’architecture.
6. Dictionnaire des variables du dataset.
7. Rapport de profilage et de qualité.
8. Tests unitaires et scénarios de validation.
9. Captures d’écran de l’application.
10. Présentation de soutenance de 20 à 30 minutes.

Le dépôt doit montrer des commits réguliers et une contribution identifiable des deux étudiants. Ne pas générer un historique de commits artificiel.

---

# 11. Règles de travail imposées à l’IA développeuse

Tu dois respecter les règles suivantes pendant toute la réalisation :

1. **Commence par inspecter le dépôt et le fichier de données.** Ne suppose jamais que les fichiers, bibliothèques ou configurations existent.
2. **Ne génère pas tout le code d’un coup.** Avance phase par phase et vérifie chaque phase.
3. Avant de coder, présente brièvement l’architecture retenue et les décisions techniques.
4. Lorsque tu modifies un fichier, donne son chemin exact et fournis son contenu complet si l’environnement ne permet pas une modification directe.
5. Écris du code Python lisible, modulaire, typé lorsque cela apporte de la clarté, avec gestion des exceptions.
6. Évite les abstractions inutiles et les dépendances superflues.
7. Ne mets jamais une clé API dans le code ou dans Git.
8. N’utilise jamais `eval()` ou `exec()` pour exécuter le code produit par le modèle.
9. Ne fais jamais confiance au SQL généré par le LLM avant validation.
10. Ne transforme jamais des identifiants en nombres flottants.
11. Ne supprime jamais automatiquement les données originales.
12. Ne présente jamais une corrélation comme une causalité.
13. N’invente jamais des résultats ou des métadonnées.
14. Ajoute des tests à chaque module important.
15. Après chaque phase, exécute les tests disponibles, corrige les erreurs et résume ce qui fonctionne.
16. Si une information manque, pose une question précise au lieu de faire une hypothèse risquée.
17. Si le fichier contient trop peu d’observations pour une analyse, indique cette limite sans gonfler artificiellement les résultats.
18. Privilégie une solution stable et démontrable plutôt qu’une fonctionnalité impressionnante mais fragile.

---

# 12. Première action à effectuer

**Ne commence pas immédiatement à coder l’application entière.**

Commence par une phase d’audit et de cadrage :

1. inspecte le fichier CSV réellement fourni ;
2. confirme ses dimensions, son encodage, son séparateur et ses colonnes ;
3. produis un profil de qualité initial ;
4. identifie les problèmes de types, dates, identifiants et valeurs manquantes ;
5. distingue les anomalies certaines des points qui nécessitent une vérification métier ;
6. propose les questions analytiques les plus pertinentes ;
7. présente l’architecture technique finale ;
8. propose un ordre de développement et les tests de validation.

À la fin de cet audit, attends la validation de l’utilisateur avant de passer à l’implémentation complète.

**Langue de travail :** explique les décisions et les étapes en français clair. Le code, les noms de variables et les commentaires peuvent être en anglais pour respecter les conventions de développement.

**Résultat attendu :** une application DataMind AI complète, fonctionnelle, sécurisée, documentée et défendable devant un jury universitaire, construite autour du dataset réel des subventions aux associations fourni par l’utilisateur.
