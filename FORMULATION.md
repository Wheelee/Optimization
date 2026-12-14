# Formulations MILP

## Notation commune

Le dépôt est le sommet 0. Les stations forment l'ensemble $N=\{1,\ldots,n\}$ et $V=N\cup\{0\}$. Les indices $p,k,l,r,t$ désignent le produit, le camion, le compartiment, la tournée et la période. On utilise les compartiments $l\in L_k$ et les créneaux de tournée $r\in R_k=\{1,\ldots,\bar R_k\}$ du camion $k$.

- $d_{ipt}$, $S_{ip}$, $C_{ip}$ et $I^0_{ip}$ donnent la consommation, le stock de sécurité, la capacité du réservoir et son stock initial.
- $Q_{kl}$ donne la capacité du compartiment et $c_{ij}$ la distance de l'arc $i\ne j$.
- Les binaires $a_{krt}$, $y_{ikrt}$, $x_{ijkrt}$ et $z_{ipklrt}$ activent une tournée, une visite, un arc et l'affectation d'un compartiment à une station et un produit.
- Les variables continues positives ou nulles $q_{ipklrt}$ et $I_{ipt}$ donnent le volume livré et le stock final.

## Problème 1

Minimiser $\sum_{k,r,t}\sum_{i\ne j}c_{ij}x_{ijkrt}$.

Pour chaque station, produit et période, en posant $I_{ip0}=I^0_{ip}$ et $v_{ipt}=\sum_{k,r,l}q_{ipklrt}$, imposer

$$
I_{ipt}=I_{ip,t-1}+v_{ipt}-d_{ipt},\qquad S_{ip}\le I_{ipt}\le C_{ip},\qquad
I_{ip,t-1}+v_{ipt}\le C_{ip}.
$$

Le stock est calculé avec les livraisons avant la consommation de la période. Le chargement partiel est permis. Chaque compartiment dessert au plus un couple station-produit par tournée.

$$
\sum_{i,p}z_{ipklrt}\le a_{krt},\qquad
q_{ipklrt}\le Q_{kl}z_{ipklrt},\qquad z_{ipklrt}\le y_{ikrt}.
$$

Pour chaque tournée, on écrit ci-dessous $a,x,y,u$ en omettant les indices $k,r,t$. Les sommes de degrés portent sur $V$ sans boucles et $i,j$ désignent des stations dans les inégalités MTZ.

$$
\sum_{j\in N}x_{0j}=\sum_{i\in N}x_{i0}=a,\qquad
\sum_{j\ne i}x_{ij}=\sum_{j\ne i}x_{ji}=y_i,\qquad y_i\le a.
$$

$$
y_i\le u_i\le n y_i,\qquad
u_i-u_j+n x_{ij}\le n-y_j\quad(i\ne j).
$$

Les $u_i$ sont des variables d'ordre continues. Un arc actif entre deux stations impose $u_j\ge u_i+1$, ce qui interdit un cycle déconnecté du dépôt.

### Variante benchmark

Le mode MCD à compartiments indivisibles et réservoirs partageables fixe $\bar R_k=1$ et $S_{ip}=0$. On impose $q_{ipklrt}=Q_{kl}z_{ipklrt}$ et on ajoute $\sum_{ipt}g_{ip}I_{ipt}$ à l'objectif, où $g_{ip}$ est le coût unitaire de détention fourni dans le fichier.

Dans cette variante, une visite impose la livraison d'au moins un compartiment plein (A12 du cours).

$$
\sum_{p\in P}\sum_{l\in L_k}z_{ipkl1t}\ge y_{ik1t}
\qquad (i\in N,\ k\in K,\ t\in T).
$$

En P1 et P2, le chargement partiel reste autorisé. Les volumes effectivement livrés sont donnés par les variables $q$.

## Problème 2

On minimise la distance avec les contraintes de stock, de chargement et de degrés ci-dessus. L'augmentation stricte des horaires de service sur chaque arc actif entre stations élimine les sous-tours. Les variables $u$ et les contraintes MTZ sont donc retirées.

Les données sont la durée de journée $D$, le temps de préparation $\phi$, le débit $\rho>0$, les temps de trajet $\tau_{ij}$, les durées de service $s_i>0$ et les fenêtres $[O_i,F_i]$. On retient que toute la livraison doit tenir dans la fenêtre.

On note $v=(k,r,t)$ un créneau de tournée. Les horaires continus positifs ou nuls $\sigma_v,\delta_v,\omega_v,h_{iv}$ désignent le début du chargement, le départ, le retour et le début du service. Le binaire $\beta_{bv}$ indique le quai $b$. La durée de chargement est $\Delta_v=\phi a_v+\sum_{i,p,l}q_{ipklrt}/\rho$.

$$
\sum_b\beta_{bv}=a_v,\qquad
\delta_v\ge \sigma_v+\Delta_v,\qquad
\sigma_v,\delta_v,\omega_v\le D a_v,\qquad
O_i y_{iv}\le h_{iv}\le (F_i-s_i)y_{iv}.
$$

Avec $U_i=\max(0,F_i-s_i)$, la propagation temporelle s'écrit

$$
\begin{aligned}
h_{jv}&\ge \delta_v+\tau_{0j}-(D+\tau_{0j})(1-x_{0jv}),\\
h_{jv}&\ge h_{iv}+s_i+\tau_{ij}-(U_i+s_i+\tau_{ij})(1-x_{ijv})\quad(i\ne j),\\
\omega_v&\ge h_{iv}+s_i+\tau_{i0}-(U_i+s_i+\tau_{i0})(1-x_{i0v}).
\end{aligned}
$$

Pour deux créneaux consécutifs $v=(k,r,t)$ et $w=(k,r+1,t)$, on impose

$$
a_w\le a_v,\qquad \sigma_w\ge\omega_v-D(1-a_w).
$$

Pour chaque paire $v,w$ de camions différents du même jour, prise une seule fois, le binaire $\theta_{vw}$ sélectionne l'ordre des chargements s'ils partagent un quai. Pour chaque quai $b$, on impose

$$
\begin{aligned}
\sigma_w &\ge \sigma_v+\Delta_v-D(3-\beta_{bv}-\beta_{bw}-\theta_{vw}),\\
\sigma_v &\ge \sigma_w+\Delta_w-D(2-\beta_{bv}-\beta_{bw}+\theta_{vw}).
\end{aligned}
$$

Lorsque les deux tournées partagent $b$, une des deux contraintes impose le non-chevauchement. Sinon, les deux sont relâchées car chaque chargement finit au plus tard à la minute $D$. Deux tournées du même camion sont déjà séparées par le retour au dépôt.
