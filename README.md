# Réapprovisionnement de stations-service

- [Formulations MILP](FORMULATION.md)
- [Problème 1](model.py) et [problème 2](model_p2.py), chacun avec sa fonction `build_model`. Les deux utilisent Gurobi.
- [Résultats de la campagne Gurobi](results/performance_gurobi.csv)

## Lancer les modèles

```powershell
rtk proxy .venv/Scripts/python -B main.py instances/mcd-10-1-3-5-1-1.dat --mode p1
rtk proxy .venv/Scripts/python -B main.py instances/mcd-10-1-3-5-1-1.dat --mode benchmark
rtk proxy .venv/Scripts/python -B main.py examples/demo.dat --mode p2
```

Le mode `benchmark` applique les hypothèses de la variante MCD décrite dans la formulation. Pour le problème 2, le fichier JSON indique notamment les quais et les fenêtres horaires. L'affichage donne les heures en minutes depuis le début de la journée.

## Générer une nouvelle instance

```powershell
rtk proxy .venv/Scripts/python -B generate_instances.py examples/essai.dat --stations 4 --seed 22
```

Le dossier `instances/` fournit déjà les fichiers publics MCD. Ils servent en P1 et en mode benchmark. Leur format contient les stocks, les demandes, les capacités et les coordonnées. Pour résoudre le P2, il faut disposer en plus des temps de trajet, des fenêtres, des durées de service, des quais et des paramètres de chargement.

Le générateur écrit deux fichiers pour une même instance synthétique. Le `.dat` contient les données logistiques. Le `.json` ajoute les stocks de sécurité, le nombre de tournées et les horaires du P2. Le P1 lit les données logistiques et les paramètres communs. Les deux modes peuvent résoudre la même paire, ce qui permet d'isoler l'effet des horaires.

La graine permet de retrouver les mêmes données. Le générateur construit des fenêtres autour d'un planning témoin qui livre la consommation de chaque jour. Les stocks reviennent ainsi à leur niveau initial, un compartiment suffit par produit pour chaque station de la tournée et les chargements se succèdent sur un seul quai. Le générateur vérifie que le planning tient dans la journée. Les fenêtres sont des données de l'instance et Gurobi choisit ses tournées.

## Refaire les essais

```powershell
rtk proxy .venv/Scripts/python -B -m unittest discover -s tests -v
rtk proxy .venv/Scripts/python -B experiments.py --output results/nouvel_essai.csv
```

La campagne utilise cinq fichiers MCD existants et six jeux synthétiques de deux à six stations, chacun testé en P1 et en P2 avec un et deux quais. Gurobi utilise un fil et une limite de cinq secondes par essai. Le CSV donne la taille du MILP, le statut, le temps de construction et de résolution, l'objectif du meilleur plan, la borne et l'écart relatif, sous forme de fraction.

Le fichier `results/all_instances_summary.csv` conserve les mesures de la campagne historique de P1.
