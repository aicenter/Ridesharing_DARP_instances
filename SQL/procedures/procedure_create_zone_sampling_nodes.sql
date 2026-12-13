------------------------------------------------------------------------------------------------------------------------
-- Creates the temporary table zone_sampling_nodes: for each zone of zones_in_area that is intersected by some
-- demand sampling edge, the array of the nodes a request position in the zone is sampled from.
--
-- The array has one element per intersecting edge (the start node of the edge), so a node is repeated for each of
-- its outgoing edges that intersects the zone. A uniformly random element of the array is therefore a uniformly
-- random intersecting edge. The spatial join is done once per zone, not once per request.
--
-- The column neighborhood is false here; add_neighborhood_zone_sampling_nodes adds the zones without edges.
--
-- Required temporary tables: zones_in_area (create_zones_in_area), demand_sampling_edges
--      (create_demand_sampling_edges)
------------------------------------------------------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE create_zone_sampling_nodes()
LANGUAGE plpgsql
AS
$$
DECLARE
    zone_count bigint;
BEGIN
    DROP TABLE IF EXISTS zone_sampling_nodes;

    RAISE NOTICE 'Creating zone sampling nodes table';

    CREATE TEMPORARY TABLE zone_sampling_nodes ON COMMIT DROP AS
    SELECT
        zones_in_area.id AS zone_id,
        array_agg(demand_sampling_edges."from") AS nodes,
        false AS neighborhood
    FROM zones_in_area
    JOIN demand_sampling_edges
        ON st_intersects(zones_in_area.geom, demand_sampling_edges.geom)
    GROUP BY zones_in_area.id;

    SELECT count(1) INTO zone_count FROM zone_sampling_nodes;
    RAISE NOTICE 'Created zone sampling nodes table with % zones.', zone_count;

    CREATE INDEX zone_sampling_nodes_zone_id_idx ON zone_sampling_nodes(zone_id);
    ANALYZE zone_sampling_nodes;
END;
$$;
