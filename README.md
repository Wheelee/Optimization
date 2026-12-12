# Réapprovisionnement de stations-service

- [Formulations MILP](FORMULATION.md)
- [Problème 1](model.py) et [problème 2](model_p2.py), chacun avec sa fonction `build_model`. Les deux utilisent Gurobi.
- [Résultats de la campagne Gurobi](results/performance_gurobi.csv)

## Environnement

Depuis la racine du projet, créer et activer un environnement Python. Les deux campagnes de validation ci-dessous utilisent gurobipy 13.0.3. La taille maximale résoluble dépend de la licence.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install gurobipy==13.0.3
```

## Lancer les modèles

```powershell
python -B main.py instances/mcd-10-1-3-5-1-1.dat --mode p1
python -B main.py instances/mcd-10-1-3-5-1-1.dat --mode benchmark
python -B main.py examples/demo.dat --mode p2
```

Le mode `benchmark` applique les hypothèses de la variante MCD décrite dans la formulation. Pour le problème 2, le fichier JSON indique notamment les quais et les fenêtres horaires. L'affichage donne les heures en minutes depuis le début de la journée.

## Générer une nouvelle instance

```powershell
python -B generate_instances.py examples/essai.dat --stations 4 --seed 22
```

Le dossier `instances/` fournit déjà les fichiers publics MCD. Ils servent en P1 et en mode benchmark. Leur format contient les stocks, les demandes, les capacités et les coordonnées. Pour résoudre le P2, il faut disposer en plus des temps de trajet, des fenêtres, des durées de service, des quais et des paramètres de chargement.

Le générateur écrit deux fichiers pour une même instance synthétique. Le `.dat` contient les données logistiques. Le `.json` ajoute les stocks de sécurité, le nombre de tournées et les horaires du P2. Le P1 lit les données logistiques et les paramètres communs. Les deux modes peuvent résoudre la même paire, ce qui permet d'isoler l'effet des horaires.

Dans le JSON, `max_trips` accepte une limite commune ou une liste de limites dans l'ordre des camions, par exemple `[1, 2]`. La clé facultative `compartment_sizes` remplace les capacités du `.dat` par une liste de capacités en litres pour chaque camion, par exemple `[[4500], [5000, 4800]]`. Le champ facultatif `minimum_delivery` fixe le lot minimal en litres par visite. Sa valeur par défaut est zéro pour autoriser les volumes continus du sujet. Un arrêt sans déchargement est alors mathématiquement possible, notamment avec des distances arrondies. Une instance peut imposer un lot par visite avec `"minimum_delivery": 1`.

La graine permet de retrouver les mêmes données. Le générateur construit des fenêtres autour d'un planning témoin qui livre la consommation de chaque jour. Les stocks reviennent ainsi à leur niveau initial, un compartiment suffit par produit pour chaque station de la tournée et les chargements se succèdent sur un seul quai. Le générateur vérifie que le planning tient dans la journée. Les fenêtres sont des données de l'instance et Gurobi choisit ses tournées.

## Refaire les essais

En P1 et P2, le JSON peut fournir les distances routières dans `distances`.
Les lignes et les colonnes suivent l'ordre du dépôt puis des stations du fichier
`.dat`. Par exemple, `[[0, 7.5], [11, 0]]` donne un aller-retour de 18,5 unités.
En l'absence de cette matrice, le programme calcule les distances arrondies à
partir des coordonnées. Les durées de trajet de P2 sont fournies séparément
dans `schedule.travel`.

```powershell
python -B -m unittest discover -s tests -v
python -B experiments.py
```

La campagne crée un nouveau CSV daté dans `results/`. L'option `--output` permet de choisir le nom d'un nouveau fichier.

La campagne utilise cinq fichiers MCD existants et six jeux synthétiques de deux à six stations, chacun testé en P1 et en P2 avec un et deux quais. Gurobi utilise un fil et une limite de cinq secondes par essai. Le CSV donne la taille du MILP, le statut, le temps de construction et de résolution, l'objectif du meilleur plan, la borne et l'écart relatif, sous forme de fraction.

Le fichier `results/all_instances_summary.csv` conserve les mesures de la campagne historique de P1.

Les [résultats à 5 s](results/validation_gurobi_13.csv) et les [résultats à 120 s](results/validation_gurobi_13_120s.csv) proviennent du même protocole sous Gurobi 13.0.3. Pour répéter le second essai, exécuter `python -B experiments.py --time-limit 120`. La limite s'applique à chaque résolution.
