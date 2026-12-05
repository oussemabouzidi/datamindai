# Audit du fichier de subventions — Phase 0

## Périmètre et méthode

Fichier audité : [`../fichier-subvdeg-2025-au-format-data-gouv.csv`](../fichier-subvdeg-2025-au-format-data-gouv.csv), chemin local `C:\Users\khoub\OneDrive\Bureau\DataMind-AI\fichier-subvdeg-2025-au-format-data-gouv.csv`.

Le fichier original a été lu en binaire puis décodé en CP1252. Le décodage UTF-8/UTF-8-SIG échoue sur les octets présents. Le CSV a été analysé avec le module standard `csv` en séparateur `;`. Les statistiques ci-dessous sont calculées à partir des 13 lignes réelles. Aucune donnée n’a été réécrite ni corrigée.

## Structure vérifiée

- Taille : 2 806 octets ; aucun BOM UTF-8.
- Encodage compatible : Windows-1252 (CP1252), vérifié par aller-retour des octets.
- Séparateur : point-virgule (`;`).
- 13 lignes de données, 16 colonnes ; chaque enregistrement contient 16 champs.
- Doublons de lignes complets : 0.
- En-têtes, dans l’ordre : `nomAttribuant`, `idAttribuant`, `dateConvention`, `referenceDecision`, `nomBeneficiaire`, `idBeneficiaire`, `rnaBeneficiaire`, `objet`, `montant`, `nature`, `conditionsVersement`, `datesPeriodeVersement`, `idRAE`, `notificationUE`, `pourcentageSubvention`, `dispositifAide`.

L’aperçu des trois premières lignes (valeurs brutes décodées) :

| nomAttribuant | dateConvention | nomBeneficiaire | montant | conditionsVersement | datesPeriodeVersement |
|---|---|---|---:|---|---|
| COMMUNE DE MANOSQUE | 20/08/2024 | ADSEA 04 | 52575.32 | UNIQUE | 12/11/2025 |
| COMMUNE DE MANOSQUE | 06/05/2025 | ASPTT | 36000 | ÉCHELONNÉ | 2025-09-08/2025-11-17 |
| COMMUNE DE MANOSQUE | 01/01/1974 | CCAS (CENTRE COMMUNAL D'ACTION SOCIALE) | 1314950 | ÉCHELONNÉ | 2025-06-12/2025-07-02/2025-08-01/2025-09-01/2025-10-01/2025-11-04/2025-12-01 |

Les identifiants et certains libellés sont omis de l’aperçu tabulaire pour éviter de présenter comme fiables des identifiants possiblement altérés.

## Profil de qualité

| Mesure | Résultat observé |
|---|---:|
| Cellules totales | 208 |
| Cellules vides | 39 (18,75 %) |
| Complétude globale (non vides / cellules totales) | 81,25 % |
| Colonnes entièrement vides | 3 |
| Doublons complets | 0 |
| Valeurs distinctes de `nomBeneficiaire` | 12 |
| Valeurs distinctes de `nomAttribuant` | 1 |

Les seules cellules vides sont dans `rnaBeneficiaire`, `idRAE` et `dispositifAide` : 13 valeurs vides dans chacune. Les champs non vides n’ont pas été soumis à une imputation ou normalisation.

### Statistiques numériques

Les colonnes `montant` et `pourcentageSubvention` sont lisibles comme nombres décimaux dans le CSV. Leur représentation physique reste toutefois une chaîne de caractères dans un CSV ; le type numérique est une interprétation analytique.

| Colonne | N | Minimum | Maximum | Moyenne | Médiane | Écart-type échantillon |
|---|---:|---:|---:|---:|---:|---:|
| `montant` | 13 | 10 000 | 1 314 950 | 162 894,79 | 36 000 | 352 537,47 |
| `pourcentageSubvention` | 13 | 1 | 1 | 1 | 1 | 0 |

Montant total observé : **2 117 632,32** dans l’unité supposée euro, à confirmer par la documentation du champ pour ce fichier. La fiche publique décrit le jeu comme concernant les subventions supérieures à 23 000 €, alors que le fichier transmis contient des montants de 10 000 et 15 000. Cet écart est une divergence de métadonnées/contenu à signaler, non à corriger automatiquement.

Le montant de 1 314 950 est un signal d’écart statistique important (il dépasse la borne supérieure IQR calculée sur ces 13 valeurs, 310 250). Cette méthode exploratoire ne prouve pas qu’il s’agit d’une erreur : la valeur doit être vérifiée auprès de la source.

## Dates et champs à forme de date

- `dateConvention` : 13/13 valeurs sont interprétables syntaxiquement comme `JJ/MM/AAAA`. L’année 1974 dans `01/01/1974` est très atypique au regard du reste du fichier, mais la date est syntaxiquement valide. Il s’agit d’une anomalie suspectée, pas d’une valeur impossible établie.
- `referenceDecision` : les 13 chaînes sont syntaxiquement de forme `JJ/MM/AAAA`, dont `25/07/1934` et `25/11/1943`. Le nom du champ désigne une référence, et non explicitement une date. Ne pas les convertir en dates métier sans dictionnaire.
- `datesPeriodeVersement` : 4 cellules contiennent une date seule en `JJ/MM/AAAA` ; 9 cellules contiennent plusieurs dates ISO `AAAA-MM-JJ` jointes par `/`. Cette hétérogénéité est confirmée. Un parseur naïf de date unique échouera pour les 9 listes ; le séparateur doit être interprété prudemment.
- Aucune chaîne examinée dans `dateConvention` ou `referenceDecision` n’échoue au format syntaxique indiqué. Cela ne valide pas leur sens métier.

## Identifiants et autres signaux

- `idAttribuant` est identique sur les 13 lignes et écrit `2,10401E+13`.
- 12 des 13 valeurs de `idBeneficiaire` ont une forme de notation scientifique avec virgule décimale et exposant, par exemple `3,17428E+13`. Deux lignes partagent le même identifiant en notation scientifique pour le bénéficiaire OCAM ; 12 chaînes d’identifiant distinctes sont observées. Ces formes sont compatibles avec une conversion ou un export tableur, mais l’altération n’est pas démontrable à partir du seul fichier.
- Une valeur de `idBeneficiaire` contient un espace insécable terminal. Il est confirmé qu’il s’agit d’un caractère blanc présent dans la chaîne ; son effet sur la validité de l’identifiant reste à vérifier.
- `nomAttribuant`, `nature`, `notificationUE` et `pourcentageSubvention` sont constants sur ce petit extrait.
- `objet` a 7 valeurs distinctes sur 13 lignes et comprend des variantes orthographiques visibles, dont `MANISFESTATIONS` et `ET ET`. Ne pas fusionner les libellés sans règle acceptée.

## Faits, anomalies et incertitudes

### Faits confirmés par le fichier

Dimensions, en-têtes, séparateur, compatibilité CP1252, absence de doublons exacts, champs vides, valeurs distinctes, statistiques numériques et formes textuelles ci-dessus sont issus directement du fichier.

### Anomalies certaines au niveau de la représentation

- 39 cellules sont vides.
- Les dates de `datesPeriodeVersement` utilisent deux formats et des séquences avec slash.
- Des identifiants sont littéralement représentés en notation scientifique ; un autre porte un espace insécable final.
- Le contenu comporte deux montants sous le seuil de 23 000 € énoncé dans la fiche publique.

Ces faits d’encodage ou de contenu ne suffisent pas à établir que les valeurs métier sont erronées.

### Anomalies suspectées

- `dateConvention = 01/01/1974` paraît probablement atypique dans le contexte des aides 2025.
- `referenceDecision` inclut des années 1934 et 1943, possiblement des références mal formées ou un champ sémantiquement différent de son nom.
- Les identifiants à exposant peuvent avoir perdu une précision ou avoir été exportés dans un format impropre à des identifiants.
- Le montant de 1 314 950 est statistiquement atypique selon IQR.
- Certaines répétitions/coquilles dans les objets peuvent correspondre à des erreurs de saisie, mais l’original doit rester intact.

### À confirmer par source ou expertise métier

- Le dictionnaire officiel du fichier Manosque : la fiche data.gouv.fr indique que la documentation du fichier est manquante.
- Le sens exact de `referenceDecision`, `notificationUE`, `pourcentageSubvention`, `idRAE` et `dispositifAide` pour cette extraction.
- La validité des SIRET/RNA et la récupération éventuelle des valeurs exactes depuis la source d’origine.
- La raison de la divergence entre seuil annoncé (> 23 000 €) et montants présents.
- La validité métier de la date 1974 et du montant atypique.

Une fiche data.gouv.fr distincte, pour des subventions publiées selon le schéma SCDL, décrit notamment `idAttribuant`/`idBeneficiaire` comme identifiants SIRET, `montant` en euros et `pourcentageSubvention` comme une part décimale (1 = 100 %). C’est un indice documentaire utile, mais cette fiche n’est pas le dictionnaire du fichier Manosque ; ces définitions ne sont donc pas considérées comme validées pour chaque colonne de ce fichier.

## Périmètre analytique

Le fichier semble contenir une sélection de subventions attribuées par une seule commune, avec 13 lignes seulement. Il permet des agrégations descriptives sur les lignes publiées, mais pas une généralisation aux associations françaises, aux autres collectivités ou à la totalité des subventions de Manosque. Il ne contient pas de variable de résultat/impact, de contrefactuel, ni de dimensions comparatives suffisantes pour inférer une causalité ou évaluer l’efficacité.

Les questions adaptées sont listées dans [`analytical_questions.md`](analytical_questions.md). Les descriptions provisoires et les taux de valeurs manquantes sont dans [`data_dictionary.md`](data_dictionary.md).

## Sources

- [Fiche officielle — SUBVENTIONS ASSOCIATIONS 2025, Commune de Manosque, data.gouv.fr](https://www.data.gouv.fr/datasets/subventions-associations-2025) : description du périmètre, producteur, mise à jour et absence de documentation de fichier.
- [Exemple de dictionnaire associé à un jeu régional conforme au schéma SCDL](https://www.data.gouv.fr/datasets/subventions-de-la-region-normandie-2016-a-2025) : utilisé uniquement comme repère de vocabulaire, pas comme définition certifiée du fichier audité.
