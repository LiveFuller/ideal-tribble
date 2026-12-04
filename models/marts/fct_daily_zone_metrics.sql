materialized = 'table', 
engine ='MergeTree()',
order by ='(datum_jizdy, pickup_location_id)'

{{ref('stg_nyc_yellow_taxi')}} left join {{ref(dim_zones)}}
group by celkem_jizd, celkove_trzby_usd,
prumerna_vzdalenost_mil, purmerne_dysko_usd