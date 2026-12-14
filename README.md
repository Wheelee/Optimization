# Réapprovisionnement de stations-service

[Rapport PDF](Rapport_Optimisation.pdf) · [Résultats des 26 résolutions](results/mesures.csv) · [Source LaTeX](rapport.tex)

Le projet minimise la distance parcourue pour approvisionner des stations-service sur plusieurs jours.
Le [premier modèle](model.py) détermine les stocks, les chargements et les tournées.
Le [second modèle](model_p2.py) ajoute les horaires de livraison et la disponibilité des quais au dépôt.

Sur les 14 instances étudiées, Gurobi a trouvé un plan pour chacune des 26 résolutions
et prouvé l’optimalité de 23 plans. Le fichier CSV contient les mesures des tableaux 4 à 6 du rapport.

## Installation

Ouvrir un terminal à la racine du projet, dans le dossier contenant [main.py](main.py).
Installer le module Gurobi dans un environnement Python disposant d'une licence
adaptée à la taille des modèles. Les essais ont utilisé Python 3.14.2 et Gurobi 13.0.3.

```bash
python3 -m pip install -r requirements.txt
python3 -B -m unittest discover -s tests -v
```

Si le fichier de licence est dans un emplacement personnalisé, définir
`GRB_LICENSE_FILE` sur la machine avant l'exécution. Les 13 tests contrôlent les
stocks, les chargements, les tournées et les horaires.

## Reproduire les 26 résolutions

Le script [experiments.py](experiments.py) relance les essais et écrit un nouveau CSV sans modifier les mesures du rapport.

```bash
python3 -B experiments.py --output results/nouvel_essai.csv
```

Le nom du nouveau CSV doit être libre. Le programme utilise un fil de calcul,
la graine Gurobi 1, un écart cible nul et une limite de 5 secondes par résolution.

- Les huit fichiers de `instances/` proviennent de [Coelho et Laporte](https://www.leandro-coelho.com/instances/multi-compartment-delivery/).
  Le mode `benchmark` limite chaque camion à une tournée par période, impose
  les compartiments pleins et une livraison à chaque visite. L'objectif additionne
  les coûts de transport et de détention.
- Le programme régénère dans un dossier temporaire six cas de 2, 4 ou 6 stations
  avec les graines 11 et 22. Il résout chaque cas en P1, en P2 avec un quai
  et en P2 avec deux quais. Les trois variantes minimisent les kilomètres parcourus.

Le CSV contient une ligne par résolution. `build_s` mesure la construction,
`solve_s` la résolution. Pour le tableau 5, regrouper les cas générés par
`variant` et `stations`, puis prendre la médiane de `solve_s` sur les deux graines.
Le tableau 6 présente `objective` en kilomètres. Le gain du deuxième quai est la
distance à un quai moins celle à deux quais. `bound` est la borne inférieure et
`gap` est une fraction, à multiplier par 100 pour un pourcentage.

Avec `OPTIMAL`, l'optimum est prouvé. Avec `TIME_LIMIT`, lire le plan disponible
et la borne séparément. Les temps, les statuts à proximité de la limite et les
solutions intermédiaires peuvent varier selon la machine et la version du solveur.

## Examiner les tournées de la section 4.4

```bash
python3 -B main.py examples/demo.dat --mode p1 --time-limit 5
python3 -B main.py examples/demo.dat --mode p2 --bays 1 --time-limit 5
python3 -B main.py examples/demo.dat --mode p2 --bays 2 --time-limit 5
```

Le fichier de démonstration a quatre stations et utilise la graine 11.
Les distances optimales sont respectivement de 107, 135 et 125 km.
Plusieurs plans peuvent atteindre la même distance. La figure du rapport
représente les chargements du premier jour d'un de ces plans par configuration.
Pour vérifier le tableau 7, additionner les distances des tournées affichées
pour chaque journée. Avec un quai, on obtient 107 km puis 28 km. Avec deux
quais, on obtient 107 km puis 18 km dans les plans illustrés.

Le programme précise les passages sans livraison. Pour P2, il distingue le
retour direct après le dernier service de l'heure de retour du modèle,
qui peut inclure une attente. La minute zéro correspond à 6 h du matin.

## Générer un autre exemple ou ouvrir un cas public

```bash
python3 -B generate_instances.py examples/essai.dat --stations 4 --seed 22
python3 -B main.py examples/essai.dat --mode p2 --bays 1 --time-limit 5
python3 -B main.py instances/mcd-10-1-3-5-1-1.dat --mode benchmark --time-limit 5
```

Le [générateur](generate_instances.py) écrit un `.dat` et son `.json` associé. Choisir un nom libre pour
conserver les anciens fichiers. Le [lecteur](instance_reader.py) traite le format MCD.
