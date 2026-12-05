# Questions analytiques — périmètre et répondabilité

Le jeu contient 13 lignes et un seul organisme attribuant. « Répondable » signifie calculable à partir des colonnes observées pour ce fichier uniquement ; cela ne garantit ni complétude de la publication ni représentativité.

## Questions répondables de façon descriptive

| # | Question | Colonnes | Réserve |
|---:|---|---|---|
| 1 | Quel est le montant total figurant dans le fichier ? | `montant` | Somme des lignes disponibles, pas nécessairement le total de toutes les aides de la commune. |
| 2 | Quel est le montant moyen, médian, minimum et maximum ? | `montant` | La moyenne est sensible à une valeur extrême et au petit effectif. |
| 3 | Quelles lignes ont les montants les plus élevés ? | `nomBeneficiaire`, `montant`, éventuellement `objet` | Afficher les enregistrements et rappeler l’incertitude sur les identifiants. |
| 4 | Quel bénéficiaire nominal est associé au montant maximal ? | `nomBeneficiaire`, `montant` | Il s’agit du nom fourni, pas d’une vérification d’identité juridique. |
| 5 | Combien de lignes et de noms de bénéficiaire distincts figurent dans le fichier ? | `nomBeneficiaire` | Les noms distincts ne sont pas forcément des entités juridiques distinctes. |
| 6 | Quels bénéficiaires ont plusieurs lignes ? | `nomBeneficiaire` | Répétition nominale ; contrôle d’identité par identifiant impossible tant que celui-ci n’est pas fiabilisé. |
| 7 | Combien de lignes relèvent de chaque `conditionsVersement` ? | `conditionsVersement` | Décrit le champ tel que publié. |
| 8 | Quel montant cumulé est associé à chaque modalité de versement ? | `conditionsVersement`, `montant` | Agrégation descriptive ; ne signifie pas que les montants ont été effectivement versés. |
| 9 | Quelle part de la somme observée est associée à chaque bénéficiaire nominal ? | `nomBeneficiaire`, `montant` | Dénominateur = somme présente dans ce fichier ; pas une part budgétaire générale. |
| 10 | Quels objets textuels sont les plus fréquents ? | `objet` | Respecter les libellés exacts ; variantes de saisie peuvent fragmenter les comptes. |
| 11 | Quels objets ou bénéficiaires apparaissent plusieurs fois ? | `objet`, `nomBeneficiaire` | Comptage de chaînes exactes, sans fusion sémantique. |
| 12 | Quelles colonnes ont des valeurs manquantes et à quel taux ? | Toutes | Les cellules vides sont observables ; leur cause ne l’est pas. |
| 13 | Quelles colonnes sont constantes dans l’extrait ? | Toutes | Constante dans 13 lignes ne signifie pas constante dans la source complète. |
| 14 | Quelles lignes portent une date `dateConvention` antérieure aux autres années observées ? | `dateConvention`, `nomBeneficiaire` | Détection de valeur atypique, pas conclusion d’erreur. |
| 15 | Quelles valeurs de `datesPeriodeVersement` sont des dates isolées ou des séquences ? | `datesPeriodeVersement` | Classification de forme seulement ; le statut prévisionnel/réalisé reste à confirmer. |
| 16 | Quelles lignes ont un identifiant en notation scientifique ou des espaces périphériques ? | `idAttribuant`, `idBeneficiaire` | Signal de contrôle qualité, pas correction ni reconstitution d’identifiant. |
| 17 | Le montant par bénéficiaire diffère-t-il selon la modalité déclarée ? | `montant`, `conditionsVersement`, `nomBeneficiaire` | Comparaison descriptive uniquement ; petit effectif, groupes déséquilibrés, aucune causalité. |
| 18 | Quelle est la distribution des montants (par exemple quartiles ou histogramme) ? | `montant` | Visualisation exploratoire ; 13 observations limitent la portée statistique. |

## Questions non répondables de façon fiable avec ce fichier seul

- **Les subventions de Manosque sont-elles toutes présentes ?** Le fichier n’établit pas l’exhaustivité ; la description de seuil > 23 000 € est en outre en tension avec deux montants plus faibles dans le CSV.
- **Les identifiants SIRET/RNA sont-ils exacts et à quelle association appartiennent-ils ?** Les valeurs en notation scientifique ne peuvent pas être restaurées sans source officielle.
- **Quel est le montant réellement payé et à quelle date ?** `datesPeriodeVersement` peut désigner des périodes prévisionnelles ; aucun statut de paiement observé ne l’établit.
- **Combien de versements exacts ont été réalisés ?** Les séquences de dates peuvent être comptées textuellement, mais la colonne ne confirme pas le nombre réalisé.
- **Quelle est la date de décision d’attribution ?** `referenceDecision` est ambiguë et ne doit pas être interprétée automatiquement comme date.
- **Le montant est-il exact ou représente-t-il un montant total pluriannuel ?** Le champ paraît numérique, mais la définition spécifique et l’unité doivent être confirmées.
- **Une modalité de versement cause-t-elle un montant supérieur ?** Aucune inférence causale n’est possible ; l’échantillon est petit et non expérimental.
- **La commune traite-t-elle les associations de manière équitable ou efficace ?** Pas de données d’impact, de besoin, de critères, de demandes rejetées ou de groupe de comparaison.
- **Comment Manosque se compare-t-elle à d’autres communes ou années ?** Aucun autre territoire ni série temporelle n’est fourni.
- **Quelle part du budget municipal est consacrée aux subventions ?** Le budget total et le périmètre de toutes les aides manquent.

L’assistant devra répondre explicitement « non déterminable avec ce fichier » à ces demandes, expliquer le manque de données et proposer une analyse descriptive voisine quand elle existe.
