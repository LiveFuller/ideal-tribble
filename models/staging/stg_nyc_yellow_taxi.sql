{{ config(materialized='view') }}
 
WITH source_data AS (
    SELECT * FROM {{ source('raw', 'nyc_yellow_taxi') }}
)
 
SELECT

    VendorID                                       AS vendor_id,
    toDate(tpep_pickup_datetime)                   AS datum_jizdy,
    toDateTime(tpep_pickup_datetime)               AS pickup_cas,
    toDateTime(tpep_dropoff_datetime)              AS dropoff_cas,
 

    round(dateDiff('second',
                   toDateTime(tpep_pickup_datetime),
                   toDateTime(tpep_dropoff_datetime)) / 60, 2) AS doba_jizdy_min,
 

    PULocationID                                   AS pickup_location_id,
    DOLocationID                                   AS dropoff_location_id,
 
 
    coalesce(passenger_count, 1)                   AS pocet_pasazeru,
    trip_distance                                  AS vzdalenost_mil,
    payment_type                                   AS platebni_metoda_kod,
 

    CASE payment_type
        WHEN 1 THEN 'Karta'
        WHEN 2 THEN 'Hotovost'
        WHEN 3 THEN 'Bez poplatku'
        WHEN 4 THEN 'Spor'
        WHEN 5 THEN 'Neznámé'
        WHEN 6 THEN 'Zrušeno'
        ELSE 'Jiné'
    END                                            AS platebni_metoda_nazev,
 

    fare_amount                                    AS sazba_usd,
    tip_amount                                     AS dysko_usd,
    {{ safe_divide('tip_amount * 100', 'fare_amount') }} AS dysko_procent,
    total_amount                                   AS celkem_usd
 
FROM source_data
 
WHERE PULocationID > 0
  AND DOLocationID > 0
  AND isFinite(total_amount)
  AND total_amount > 0
  AND isFinite(trip_distance)
  AND trip_distance > 0
  AND isFinite(fare_amount)
  AND fare_amount > 0
  AND isFinite(tip_amount)
  AND tip_amount >= 0
  AND tpep_dropoff_datetime > tpep_pickup_datetime
