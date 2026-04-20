# Glossaire Data Science

## Moyenne
La valeur moyenne d'une metrique. C'est utile pour resumer un joueur, mais ca cache la variance.

## Ecart-type
Mesure la dispersion autour de la moyenne. Plus il est haut, plus les matchs sont irreguliers.

## Coefficient de variation (CV)
`ecart-type / moyenne`. C'est une bonne metrique pour comparer la stabilite entre joueurs avec des niveaux de score differents.

## IQR
Ecart interquartile. Mesure l'etendue entre le 25e et le 75e percentile. Plus robuste que l'ecart-type quand il y a des matchs tres extremes.

## Intervalle de confiance
Fourchette plausible autour d'une moyenne ou d'un winrate. Plus il est large, plus l'estimation est fragile.

## Taille d'effet
Mesure si une difference est petite ou importante en pratique. C'est complementaire a la p-value.

## p-value
Probabilite d'observer un ecart au moins aussi fort si l'effet reel etait nul. Ce n'est pas une taille d'effet.

## q-value
p-value corrigee pour tests multiples avec Benjamini-Hochberg. Plus adaptee quand on compare beaucoup de duos, trios ou matchups.

## Correction BH
Correction Benjamini-Hochberg. Elle limite les faux positifs quand on teste plein d'hypotheses en parallele.

## Cohen's h
Taille d'effet pour comparer deux proportions, par exemple un winrate observe contre un winrate attendu.

## Wilson interval
Intervalle de confiance robuste pour un winrate sur un petit echantillon.

## PCA
Projection lineaire qui compresse beaucoup de metriques en 2 dimensions pour visualiser les profils.

## Signal statistique vs signal utile
Un resultat peut etre statistiquement significatif mais pratiquement minime. Il faut toujours lire ensemble:

- p-value ou q-value
- taille d'effet
- taille de l'echantillon

## Signal descriptif vs causal
Tes analyses actuelles sont surtout descriptives. Elles montrent des associations, pas une causalite prouvee.
