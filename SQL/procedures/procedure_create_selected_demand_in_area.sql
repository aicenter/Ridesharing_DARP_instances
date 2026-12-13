------------------------------------------------------------------------------------------------------------------------
-- Creates the temporary table selected_demand_in_area: the requests of selected_demand with both the origin and the
-- destination zone in zones_in_area. Only the ids are stored (the request and its zones); copying the zone
-- geometries to every request takes gigabytes for a few hundred thousand requests.
--
-- Required temporary tables: selected_demand (create_selected_demand), zones_in_area (create_zones_in_area)
------------------------------------------------------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE create_selected_demand_in_area()
LANGUAGE plpgsql
AS
$$
DECLARE
    demand_count bigint;
    outside_request_count bigint;
BEGIN
    DROP TABLE IF EXISTS selected_demand_in_area;

    RAISE NOTICE 'Creating selected demand in area table from zones_in_area';

    CREATE TEMPORARY TABLE selected_demand_in_area ON COMMIT DROP AS
    SELECT
        selected_demand.id,
        oz.id AS origin_zone_id,
        dz.id AS destination_zone_id
    FROM selected_demand
    JOIN zones_in_area AS oz
        ON selected_demand.origin = oz.id
    JOIN zones_in_area AS dz
        ON selected_demand.destination = dz.id;

    SELECT count(1) INTO demand_count FROM selected_demand_in_area;
    RAISE NOTICE 'Created selected demand in area table with % requests.', demand_count;

    ANALYZE selected_demand_in_area;

    SELECT count(1) - demand_count INTO outside_request_count FROM selected_demand;

    IF outside_request_count > 0 THEN
        RAISE NOTICE '% requests will be ignored because their origin or destination zone is outside the selected area threshold.', outside_request_count;
    END IF;
END;
$$;
