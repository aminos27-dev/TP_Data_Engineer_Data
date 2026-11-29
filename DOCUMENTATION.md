# Modélisation des données de la compagnie aérienne

Une réservation est un événement daté. Elle constitue le **fait** que l’on compte ou dont on additionne le montant. Les passagers, les vols, les aéroports et les devises sont les **dimensions** qui donnent du contexte à cet événement.

## Des exports bruts aux tables Silver

La couche Bronze conserve les CSV bruts. En Silver, les référentiels sont chargés par **upsert**, ce qui ajoute les nouveaux identifiants et actualise les lignes déjà connues. Les réservations s’accumulent au fil des jours.

| Source | Observations sur les exports | Chargement en Silver |
| --- | --- | --- |
| Aéroports | Les mêmes 80 aéroports figurent dans `init/` et dans les exports des 1er et 2 septembre 2025, avec les mêmes informations. | Upsert par `airport_id`. |
| Vols | Entre le 1er et le 2 septembre, 419 fiches restent identiques, deux apparaissent et une disparaît. | Upsert par `flight_id`. |
| Passagers | Le 1er septembre, les fichiers EN et FR ne partagent aucun identifiant. Entre le 1er et le 2, une fiche change dans chaque source. | Harmoniser les noms de colonnes, les dates de naissance et d’inscription et les valeurs de genre. Réunir les deux fichiers, puis faire l’upsert par `passenger_id`. |
| Réservations | Les exports des 1er et 2 septembre contiennent chacun les réservations de leur journée. Aucun `booking_id` n’est commun aux deux fichiers. | Insérer les nouveaux `booking_id` et ignorer ceux déjà chargés. |

Après le chargement de `init/` et du 1er septembre, on attend **1 618 réservations distinctes** (480 initiales et 1 138 nouvelles). Rejouer un export de réservations ne crée aucun doublon. Ces comparaisons d’identifiants sont reproductibles avec le [script d’exploration des sources](analyses/exploration_sources.py).

## Mises à jour et historique

Chaque export d’aéroports et de vols décrit l’état complet de son référentiel pour la journée. Pour les passagers, cet état est obtenu en réunissant les fichiers EN et FR. Quand un identifiant disparaît du référentiel, sa ligne est conservée avec `is_active = FALSE` et la date de sa disparition dans `deleted_date`. Si l’identifiant réapparaît, la ligne est réactivée et `deleted_date` est remise à `NULL`.

La réservation `B001511` du 1er septembre reste ainsi rattachée au vol `F0162`, désactivé le 2 septembre. Les dimensions gardent toutefois seulement la dernière valeur connue de chaque attribut. Si un vol change d’appareil, une analyse des réservations passées utilise sa dernière affectation connue. De même, un export qui corrige une réservation déjà chargée laisse sa première version en place.

## Modèle Gold

Dans ce schéma en étoile, `fact_booking` contient **une ligne par `booking_id`**. Chaque réservation est reliée au passager, au vol, à l’aéroport de départ et à la devise du paiement.

```mermaid
erDiagram
    dim_passenger ||--o{ fact_booking : passenger_id
    dim_flight    ||--o{ fact_booking : flight_id
    dim_airport   ||--o{ fact_booking : airport_id
    dim_currency  ||--o{ fact_booking : currency
```

- `dim_flight` calcule la durée du vol en minutes (`duration_minutes`). Les horaires sont supposés exprimés dans le même référentiel horaire et les vols durent moins de 24 heures. Une heure d’arrivée antérieure à celle du départ indique donc une arrivée le lendemain.
- `dim_passenger` classe les passagers par tranche d’âge (`age_group`) selon leur âge révolu au 30 septembre 2025. Cette date fixe rend le calcul reproductible.
- `fact_booking` calcule `amount_eur` en multipliant le montant d’origine par le taux fixe `rate_to_eur` de `dim_currency`.
- `agg_daily_airline_revenue` regroupe les réservations par date de réservation et par compagnie aérienne. Chaque ligne donne le nombre de réservations (`booking_count`) et leur montant total en euros (`revenue_eur`).
