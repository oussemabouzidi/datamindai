# Dictionnaire de données — fichier Manosque 2025

Les descriptions sont provisoires et fondées sur les noms, formats et valeurs observées. La fiche officielle du fichier Manosque signale que sa documentation détaillée est manquante. La « valeur physique » d’un CSV est du texte délimité ; les types logiques ci-dessous sont inférés sans modification des valeurs brutes.

Taux de valeurs manquantes calculé sur 13 lignes. Une cellule vide est comptée manquante ; aucune imputation n’est faite.

| Colonne exacte | Type physique observé | Type logique probable | Signification provisoire | Exemple(s) réel(s) | Manquants | Précautions |
|---|---|---|---|---|---:|---|
| `nomAttribuant` | Texte CP1252 | Catégorie/texte | Organisme public attribuant | `COMMUNE DE MANOSQUE` | 0/13 (0 %) | Une seule valeur observée ; aucune comparaison entre attribuants possible. |
| `idAttribuant` | Texte CP1252 | Identifiant | Identifiant de l’organisme attribuant, possiblement SIRET selon le schéma usuel | `2,10401E+13` | 0/13 (0 %) | Notation scientifique littérale ; ne pas convertir en nombre ni reconstruire. Vérifier auprès de la source. |
| `dateConvention` | Texte CP1252 | Date probable | Date associée à la convention | `20/08/2024`, `06/05/2025`, `01/01/1974` | 0/13 (0 %) | Syntaxe JJ/MM/AAAA. La date 1974 est suspecte contextuellement ; conserver la chaîne et demander validation métier avant interprétation. |
| `referenceDecision` | Texte CP1252 | Référence (malgré aspect date) | Référence administrative de décision | `25/05/2021`, `25/07/1934`, `25/11/1943` | 0/13 (0 %) | Toutes les valeurs ressemblent syntaxiquement à JJ/MM/AAAA, mais ne pas traiter comme date sans dictionnaire officiel. |
| `nomBeneficiaire` | Texte CP1252 | Catégorie/texte | Nom affiché du bénéficiaire | `ADSEA 04`, `ASPTT`, `OCAM (...)` | 0/13 (0 %) | 12 valeurs distinctes. Un nom répété ne prouve pas à lui seul une identité juridique identique. |
| `idBeneficiaire` | Texte CP1252 | Identifiant | Identifiant du bénéficiaire, possiblement SIRET | `3,17428E+13`, `35271432300024` | 0/13 (0 %) | 12 valeurs sur 13 sous notation scientifique ; un espace insécable terminal. Ne pas convertir, compléter ou normaliser sans validation. |
| `rnaBeneficiaire` | Texte vide | Identifiant éventuel | Identifiant RNA du bénéficiaire | Aucune valeur | 13/13 (100 %) | Colonne inexploitable sur cet extrait ; absence n’équivaut pas à absence de statut associatif. |
| `objet` | Texte CP1252 | Texte libre | Objet ou action financée | `FONCTIONNEMENT 2025`, `FINANCEMENT DE L'OPÉRATION ...` | 0/13 (0 %) | 7 valeurs distinctes ; variantes/coquilles observables. Analyse lexicale possible, mais ne pas harmoniser silencieusement. |
| `montant` | Texte CP1252 | Numérique | Montant de la subvention ; unité euro probable | `52575.32`, `36000`, `1314950` | 0/13 (0 %) | La fiche du fichier parle de subventions en euros, mais confirmer le dictionnaire spécifique. Une valeur est très atypique selon IQR. |
| `nature` | Texte CP1252 | Catégorie | Nature de la subvention | `aide en numéraire` | 0/13 (0 %) | Valeur constante sur les 13 lignes ; la dimension ne permet pas une comparaison. |
| `conditionsVersement` | Texte CP1252 | Catégorie | Modalité/condition de versement | `UNIQUE`, `ÉCHELONNÉ` | 0/13 (0 %) | Deux modalités observées. Ne pas confondre modalités avec nombre exact de paiements réalisés. |
| `datesPeriodeVersement` | Texte CP1252 | Texte structuré, dates possibles | Date ou période prévisionnelle de versement | `12/11/2025`, `2025-09-08/2025-11-17` | 0/13 (0 %) | Quatre dates seules en JJ/MM/AAAA ; neuf séquences ISO avec slash. Ne pas parser le slash comme date unique ni présumer du statut réalisé/prévisionnel. |
| `idRAE` | Texte vide | Identifiant éventuel | Identifiant au répertoire des aides aux entreprises, selon schéma usuel | Aucune valeur | 13/13 (100 %) | Définition à confirmer ; aucune analyse possible sur ce fichier. |
| `notificationUE` | Texte CP1252 | Catégorie/indicateur | Information relative à notification UE, sens exact à documenter | `NON` | 0/13 (0 %) | Valeur constante. Ne pas déduire d’autres statuts juridiques sans documentation. |
| `pourcentageSubvention` | Texte CP1252 | Numérique (unité incertaine) | Proportion ou taux associé à la subvention | `1` | 0/13 (0 %) | Toujours 1. Un autre jeu SCDL interprète 1 comme 100 %, mais cette interprétation doit être validée pour ce fichier précis. |
| `dispositifAide` | Texte vide | Catégorie/identifiant éventuel | Dispositif d’aide associé | Aucune valeur | 13/13 (100 %) | Définition exacte à confirmer ; aucune analyse possible sur cet extrait. |

## Référence documentaire et niveau de confiance

La fiche officielle de Manosque décrit le fichier comme une liste de subventions 2025 supérieures à 23 000 €, mais signale que la documentation du fichier est absente. Une page distincte concernant des données de subventions suivant le schéma SCDL documente des noms de colonnes proches (SIRET, RNA, montant en euros, part décimale). Elle sert uniquement à formuler des hypothèses ; elle ne remplace pas une validation du producteur Manosque.

Références : [jeu Manosque sur data.gouv.fr](https://www.data.gouv.fr/datasets/subventions-associations-2025) ; [jeu régional avec description d’attributs SCDL](https://www.data.gouv.fr/datasets/subventions-de-la-region-normandie-2016-a-2025).
