# Problème 1 · Réapprovisionnement multi-période

Le MILP choisit les périodes de livraison, les quantités, les affectations aux compartiments et les tournées. Chaque cuve a son propre stock de sécurité. Le dépôt dispose d'une quantité suffisante de chaque produit. Les livraisons d'une période précèdent sa consommation.

Le [rapport PDF](Rapport_probleme_1.pdf) et sa [source LaTeX](Rapport_probleme_1.tex) décrivent la formulation, les tests et les résultats. Les données et les CSV cités dans le rapport se trouvent dans `instances/` et `results/`. Le fichier [benchmark_complet.csv](results/benchmark_complet.csv) retrace le lot HiGHS interrompu après 62 instances.

## Exécution

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python main.py examples/problem_1_general.json
python main.py instances/mcd-10-1-3-5-1-1.dat --mode benchmark
python main.py instances/mcd-10-1-3-5-3-1.dat --mode benchmark --solver highs --time-limit 15
```

Les scripts ont été vérifiés avec Python 3.12. Gurobi construit le modèle. L'option `--solver highs` résout la même matrice MILP via SciPy. La licence Gurobi de taille limitée permet de construire la matrice pour HiGHS. [Documentation de SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html)

Les deux modes répondent aux configurations suivantes.

| Mode | Tournées par camion et par période | Compartiments utilisés | Objectif |
|---|---|---|---|
| `general` | Plafond configurable par camion | Charge partielle autorisée | Distance totale |
| `benchmark` | Au plus une | Charge complète obligatoire | Distance totale et coût de stockage |

Le benchmark prend un stock de sécurité nul. Une cuve peut recevoir plusieurs livraisons d'une même période dans les deux modes. Les distances MCD sont euclidiennes, arrondies à l'entier le plus proche comme dans le lecteur C++ de référence. [Instances MCD et lecteur C++](https://www.leandro-coelho.com/instances/multi-compartment-delivery/) · [Coelho et Laporte, formulation de référence](https://www.cirrelt.ca/documentstravail/cirrelt-2013-39.pdf#page=17)

## Instances générales

Les tableaux du [fichier exemple](examples/problem_1_general.json) sont fournis sans ligne ou colonne fictive. L'index 0 de `distances` représente le dépôt. Les lignes de `compartment_sizes` contiennent les capacités d'un camion et peuvent avoir des longueurs différentes. `max_trips` est un entier commun ou une liste de limites dans le même ordre que les camions. Les tableaux de stock et de capacité sont organisés par station et par produit. Celui de `demand` ajoute les périodes sur le dernier axe. `holding_cost` est facultatif en JSON et vaut zéro par défaut.

L'exemple impose deux tournées du camion 1 à la deuxième période. Elles livrent 11 unités du produit 1 et 5 du produit 2. Le coût optimal est **40** et les stocks finaux sont **2** et **3**. Les [exports LP](results/problem_1.lp) et [solution](results/problem_1.sol) correspondent à cet exemple.

Le générateur accepte une graine pour reproduire le même fichier. Il construit les demandes et les capacités à partir d'un plan réalisable où chaque station reçoit sa demande à chaque période lors d'une tournée dédiée.

```sh
python generate_instance.py instance_42.json --stations 3 --products 2 --trucks 2 --periods 2 --seed 42
python check_instance.py instance_42.json
python main.py instance_42.json
```

## Formulation MILP

Les indices $i,j$ désignent les lieux, dont le dépôt $0$. Les stations sont les lieux $1,\ldots,n$. Les indices $p,k,l,r,t$ désignent le produit, le camion, un compartiment du camion, une de ses tournées possibles et la période. Les données sont les distances $c_{ij}$, les demandes $d_{ipt}$, les stocks initiaux $I_{ip0}$, les stocks de sécurité $S_{ip}$, les capacités des cuves $C_{ip}$ et celles des compartiments $Q_{kl}$.

| Variable | Domaine et rôle |
|---|---|
| $I_{ipt}$ | Stock continu en fin de période |
| $q_{ipklrt}$ | Quantité continue livrée par le compartiment |
| $z_{ipklrt}$ | Binaire d'affectation d'un compartiment à une station et à un produit |
| $a_{krt}$ | Binaire d'activation de la tournée |
| $y_{ikrt}$ | Binaire de visite d'une station |
| $x_{ijkrt}$ | Binaire d'utilisation d'un arc orienté $i\ne j$ |
| $u_{ikrt}$ | Ordre de passage continu pour éliminer les sous-tours |

L'objectif général est $\min \sum_{i\ne j,k,r,t} c_{ij}x_{ijkrt}$. Le mode benchmark ajoute $\sum_{i,p,t}h_{ip}I_{ipt}$, où $h_{ip}$ est le coût unitaire de stockage.

- **Stocks.** Avec $D_{ipt}=\sum_{k,l,r}q_{ipklrt}$, le bilan est $I_{ipt}=I_{ip,t-1}+D_{ipt}-d_{ipt}$. Les bornes sont $S_{ip}\le I_{ipt}\le C_{ip}$ et $I_{ip,t-1}+D_{ipt}\le C_{ip}$.
- **Compartiments.** Chaque compartiment vérifie $\sum_{i,p}z_{ipklrt}\le a_{krt}$. Les liens de livraison et de visite sont $0\le q_{ipklrt}\le Q_{kl}z_{ipklrt}$ et $z_{ipklrt}\le y_{ikrt}$. En mode benchmark, $q_{ipklrt}=Q_{kl}z_{ipklrt}$ et $y_{ikrt}\le\sum_{p,l}z_{ipklrt}$.
- **Routage.** Pour chaque tournée, la somme des arcs sortants du dépôt et celle des arcs entrants valent chacune $a_{krt}$. À chaque station, les deux sommes valent chacune $y_{ikrt}\le a_{krt}$. Le nombre d'indices $r$ disponibles borne le nombre de tournées par camion et par période.
- **Sous-tours.** Les contraintes $y_{ikrt}\le u_{ikrt}\le n y_{ikrt}$ et $u_{ikrt}-u_{jkrt}+n x_{ijkrt}\le n-y_{jkrt}$ imposent un ordre strict sur les arcs utilisés entre stations. Un cycle sans dépôt est donc impossible.

## Expériences sur les instances MCD

Le lecteur a validé les données des 670 fichiers. Ils contiennent de 10 à 50 stations et des horizons de 1, 3 ou 5 périodes. La comparaison couvre 12 instances choisies pour représenter ces cinq tailles et ces trois horizons. Les deux solveurs ont reçu le même MILP avec une limite de 15 secondes par instance. Les mesures proviennent d'une exécution Windows avec Gurobi 13.0.3 et HiGHS 1.12.0 via SciPy 1.18.1. [Résultats de la comparaison](results/benchmark_comparison.csv)

| Solveur | Optima prouvés | Solutions faisables à la limite | Limites de licence |
|---|---:|---:|---:|
| Gurobi | 5 | 0 | 7 |
| HiGHS | 5 | 7 | 0 |

Sur les cinq instances traitées à l'optimum par les deux solveurs, les coûts coïncident et le temps de résolution médian est de 0,087 s pour Gurobi et 0,215 s pour HiGHS. La première instance donne 1 041,33, dont 716 de transport et 325,33 de stockage. Sur les sept résolutions interrompues à la limite, l'écart de HiGHS varie de 7,20 % à 75,85 %. La plus grande instance de l'échantillon compte 159 504 variables. Cette comparaison mesure une exécution et un budget donnés. La licence limite la comparaison de vitesse aux cinq petites instances communes.

Pour reproduire la comparaison, exécuter ces commandes PowerShell depuis la racine du dépôt. `--resume` complète le CSV par instance, solveur et limite de temps. Sans `--pattern`, le script prend les 670 fichiers.

```powershell
$sample = @(
  '--pattern', 'mcd-10-1-3-5-1-?.dat',
  '--pattern', 'mcd-10-1-3-5-3-1.dat',
  '--pattern', 'mcd-10-2-3-6-3-1.dat',
  '--pattern', 'mcd-10-3-3-10-5-1.dat',
  '--pattern', 'mcd-20-1-3-8-1-1.dat',
  '--pattern', 'mcd-30-1-3-12-3-1.dat',
  '--pattern', 'mcd-40-1-3-15-1-1.dat',
  '--pattern', 'mcd-50-1-3-18-3-1.dat'
)
python run_all_instances.py @sample --time-limit 15 --solver gurobi --output results/reproduction.csv
python run_all_instances.py @sample --time-limit 15 --solver highs --output results/reproduction.csv --resume
```

### Plans faisables sur les 670 instances

Le script `benchmark_heuristic.py` exploite la capacité uniforme des compartiments à l'intérieur de chaque instance MCD du corpus. Pour chaque cuve, il détermine les périodes admissibles de chaque compartiment plein selon la place disponible et la date à laquelle le stock serait épuisé. Il place ces livraisons sous la limite de compartiments disponibles, puis les regroupe par voisinage géographique. Il choisit le meilleur ordre de visite de chaque groupe et recalcule les stocks, les charges et les coûts du plan.

La méthode a produit un plan faisable vérifié pour chacun des 670 fichiers. Le coût constitue une borne supérieure pour le benchmark. Les tournées sont optimisées à l'intérieur des groupes construits et l'optimalité du plan complet reste à établir par le MILP. [Résultats de l'heuristique](results/benchmark_heuristique.csv)

```sh
python benchmark_heuristic.py --output results/benchmark_heuristique_reproduction.csv
python benchmark_heuristic.py --pattern mcd-50-1-3-18-3-1.dat --show-plan --output results/plan_50_stations.csv
```
