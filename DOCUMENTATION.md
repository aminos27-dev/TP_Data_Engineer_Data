# Modélisation des données de la compagnie aérienne

Entre le 1er et le 2 septembre 2025, les deux fichiers contiennent les mêmes 80 aéroports, avec des informations identiques. Pour les vols, 419 identifiants sont présents les deux jours avec les mêmes caractéristiques. Deux vols apparaissent dans le second fichier et un vol du premier en est absent. Je prévois de conserver ce vol dans l’entrepôt en le marquant inactif afin que les réservations passées puissent toujours être reliées à leur vol.

Les deux sources de passagers utilisent des noms de colonnes et des formats de date différents. Pour les réunir dans une même table, je vais harmoniser les noms des colonnes et convertir les dates de naissance dans un type commun.


## Exploration des passagers et des réservations

Dans les fichiers de passagers EN et FR comparés, aucun identifiant de passager n’est commun aux deux sources.

Le fichier de réservations du 1er septembre 2025 contient uniquement des réservations datées du 1er. Celui du 2 septembre contient uniquement des réservations datées du 2. Aucun `booking_id` n’apparaît dans les deux fichiers.
Sur ces deux jours, on observe donc un export quotidien. En Silver, nous cumulerons les réservations et utiliserons `booking_id` pour éviter les doublons si une même journée est chargée deux fois.


Le fichier du 1er septembre reprend les 80 aéroports de l’état initial. Il contient aussi 1 138 nouvelles réservations, toutes distinctes des 480 réservations initiales. Après ces deux chargements, on doit donc retrouver 1 618 réservations distinctes dans l’entrepôt.


Nous supposons que les horaires de départ et d’arrivée sont exprimés dans le même référentiel horaire et que les vols durent moins de 24 heures. Une heure d’arrivée antérieure à l’heure de départ correspond donc à une arrivée le lendemain.


Les tranches d’âge sont calculées à partir de l’âge révolu au 30 septembre 2025. Cette date fixe permet de reproduire l’analyse lors de chaque exécution.


## Modèle Gold

Une ligne de `fact_booking` représente une réservation identifiée par `booking_id`.
Les dimensions permettent de savoir qui a réservé, sur quel vol, depuis quel
aéroport et dans quelle devise. Le taux de `dim_currency` permet de calculer
`amount_eur` et d’additionner les montants dans une même monnaie.

```mermaid
erDiagram
    dim_passenger ||--o{ fact_booking : passenger_id
    dim_flight    ||--o{ fact_booking : flight_id
    dim_airport   ||--o{ fact_booking : airport_id
    dim_currency  ||--o{ fact_booking : currency
```

En Silver, chaque réservation est insérée une seule fois par `booking_id`.
Les aéroports, les vols et les passagers sont mis à jour par identifiant.
Lorsqu’un identifiant disparaît de l’export complet, sa ligne est conservée
avec `is_active = FALSE` et la date de disparition dans `deleted_date`.
Par exemple, la réservation `B001511` du 1er septembre reste reliée au vol
`F0162`, devenu inactif le 2 septembre. Une limite du modèle est que les
dimensions conservent la dernière valeur connue de chaque attribut. Si un vol
change d’appareil, seule sa dernière affectation figure dans `dim_flight`.

La table `agg_daily_airline_revenue` résume les réservations par date de
réservation et par compagnie. Chaque ligne donne leur nombre et leur montant
total en euros.


[Voir le code des vérifications](analyses/exploration_sources.py)

