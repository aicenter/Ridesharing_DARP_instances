------------------------------------------------------------------------------------------------------------------------
-- Samples the origin and destination nodes of the selected demand requests and inserts them into trip_locations.
--
-- The demand is recorded between zones. The nodes a position in a zone is sampled from are computed once per zone
-- (create_zone_sampling_nodes; zones without edges use the edges of their neighborhood zones,
-- add_neighborhood_zone_sampling_nodes), and each request gets a random one for its origin and one for its
-- destination. Requests with a zone outside the area are ignored. Requests with a zone without nodes even in its
-- neighborhood are left without positions; more than 5 % of such requests raise an exception.
------------------------------------------------------------------------------------------------------------------------
-- replaced by add_neighborhood_zone_sampling_nodes
DROP FUNCTION IF EXISTS sample_demand_positions_with_neighborhood(smallint, integer, bigint);

CREATE OR REPLACE PROCEDURE generate_demand_positions(
    IN p_area_id smallint,
    IN p_demand_dataset_ids integer[],
    IN p_trip_location_set_id integer DEFAULT NULL,
    IN p_trip_location_set_description varchar DEFAULT NULL,
    IN p_start_time timestamp DEFAULT NULL,
    IN p_end_time timestamp DEFAULT NULL,
    IN p_zone_types smallint[] DEFAULT NULL,
    IN p_ignored_zones bigint[] DEFAULT NULL
)
LANGUAGE plpgsql
AS
$$
DECLARE
    v_trip_location_set_id integer;
    v_in_area_trip_count bigint;
    v_existing_location_count bigint;
    v_missing_count integer;
    v_inserted_count bigint;
    v_missing_node_zones bigint[];
    v_unmatched_request_count bigint := 0;
    v_unmatched_request_ratio numeric;
    v_unmatched_request_threshold_ratio numeric := 0.05;
BEGIN
    IF p_demand_dataset_ids IS NULL OR cardinality(p_demand_dataset_ids) = 0 THEN
        RAISE EXCEPTION 'p_demand_dataset_ids must contain at least one dataset id.';
    END IF;

    IF p_start_time IS NOT NULL AND p_end_time IS NOT NULL AND p_start_time > p_end_time THEN
        RAISE EXCEPTION 'p_start_time (%) must be before or equal to p_end_time (%).', p_start_time, p_end_time;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM areas WHERE id = p_area_id) THEN
        RAISE EXCEPTION 'areas.id=% does not exist.', p_area_id;
    END IF;

    v_trip_location_set_id := resolve_trip_location_set(
        p_trip_location_set_id,
        p_trip_location_set_description
    );
    RAISE NOTICE 'Using trip_location_sets.id=%.', v_trip_location_set_id;

    CALL create_demand_sampling_edges(p_area_id);

    CALL create_selected_demand(p_demand_dataset_ids, p_start_time, p_end_time, p_ignored_zones);

    PERFORM validate_selected_demand_zones(p_zone_types);

    CALL create_zones_in_area(p_area_id, p_zone_types);

    CALL create_selected_demand_in_area();

    SELECT count(1) INTO v_in_area_trip_count FROM selected_demand_in_area;

    SELECT count(1)
    INTO v_existing_location_count
    FROM trip_locations
    JOIN selected_demand_in_area
        ON trip_locations.request_id = selected_demand_in_area.id
        AND trip_locations.set = v_trip_location_set_id;

    IF v_existing_location_count > 0 THEN
        RAISE EXCEPTION '% trip_locations rows already exist for trip_location_sets.id=% and the selected in-area demand.',
            v_existing_location_count, v_trip_location_set_id;
    END IF;

    CALL create_zone_sampling_nodes();

    v_missing_count := count_used_zones_without_nodes();

    IF v_missing_count > 0 THEN
        CALL add_neighborhood_zone_sampling_nodes(p_area_id);
    END IF;

    -- requests whose origin or destination zone has no nodes even in its neighborhood
    SELECT array_agg(used_zones.zone_id ORDER BY used_zones.zone_id)
    INTO v_missing_node_zones
    FROM (
        SELECT origin_zone_id AS zone_id FROM selected_demand_in_area
        UNION
        SELECT destination_zone_id AS zone_id FROM selected_demand_in_area
    ) AS used_zones
    WHERE NOT EXISTS (
        SELECT 1 FROM zone_sampling_nodes WHERE zone_sampling_nodes.zone_id = used_zones.zone_id
    );

    IF v_missing_node_zones IS NOT NULL THEN
        SELECT count(1)
        INTO v_unmatched_request_count
        FROM selected_demand_in_area
        WHERE origin_zone_id = ANY(v_missing_node_zones)
            OR destination_zone_id = ANY(v_missing_node_zones);

        v_unmatched_request_ratio := v_unmatched_request_count::numeric / v_in_area_trip_count::numeric;

        IF v_unmatched_request_ratio > v_unmatched_request_threshold_ratio THEN
            RAISE EXCEPTION 'Joining failed even for neighborhood zones. % in-area requests have no matching origin/destination nodes (% %% of % requests), above threshold 5%%. Zone ids: %.',
                v_unmatched_request_count,
                round(100 * v_unmatched_request_ratio, 2),
                v_in_area_trip_count,
                v_missing_node_zones;
        END IF;

        RAISE NOTICE '% in-area requests will be left without positions because no origin/destination nodes were found even in neighborhood zones (% %% of % requests). Threshold is 5%%. Zone ids: %.',
            v_unmatched_request_count,
            round(100 * v_unmatched_request_ratio, 2),
            v_in_area_trip_count,
            v_missing_node_zones;
    END IF;

    -- a uniformly random element of the node array of the zone, see create_zone_sampling_nodes
    INSERT INTO trip_locations(request_id, origin, destination, set)
    SELECT
        selected_demand_in_area.id,
        origin_nodes.nodes[1 + floor(random() * cardinality(origin_nodes.nodes))::integer] AS origin,
        destination_nodes.nodes[1 + floor(random() * cardinality(destination_nodes.nodes))::integer] AS destination,
        v_trip_location_set_id AS set
    FROM selected_demand_in_area
    JOIN zone_sampling_nodes AS origin_nodes
        ON origin_nodes.zone_id = selected_demand_in_area.origin_zone_id
    JOIN zone_sampling_nodes AS destination_nodes
        ON destination_nodes.zone_id = selected_demand_in_area.destination_zone_id;

    GET DIAGNOSTICS v_inserted_count = ROW_COUNT;

    IF v_inserted_count <> v_in_area_trip_count - v_unmatched_request_count THEN
        RAISE EXCEPTION 'Inserted % trip_locations rows, but % in-area demand requests have origin/destination nodes.',
            v_inserted_count, v_in_area_trip_count - v_unmatched_request_count;
    END IF;

    RAISE NOTICE 'Inserted % trip_locations rows for trip_location_sets.id=%.', v_inserted_count, v_trip_location_set_id;

    DROP TABLE IF EXISTS zone_sampling_nodes;
    DROP TABLE IF EXISTS selected_demand_in_area;
    DROP TABLE IF EXISTS selected_demand;
    DROP TABLE IF EXISTS zones_in_area;
    DROP TABLE IF EXISTS demand_sampling_edges;
END;
$$;
