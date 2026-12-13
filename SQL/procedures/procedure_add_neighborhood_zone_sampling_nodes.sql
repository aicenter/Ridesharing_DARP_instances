------------------------------------------------------------------------------------------------------------------------
-- Adds to zone_sampling_nodes the zones used by selected_demand_in_area that are not intersected by any demand
-- sampling edge: their positions are sampled from the edges of their neighborhood, i.e., of all zones (of any
-- type) that intersect both the zone and the area. The array has one element per pair of a neighborhood zone and
-- an edge intersecting it. Zones without edges even in the neighborhood are not added.
--
-- Required temporary tables: zone_sampling_nodes (create_zone_sampling_nodes), selected_demand_in_area
--      (create_selected_demand_in_area), zones_in_area, demand_sampling_edges
------------------------------------------------------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE add_neighborhood_zone_sampling_nodes(IN p_area_id smallint)
LANGUAGE plpgsql
AS
$$
DECLARE
    zone_count bigint;
BEGIN
    RAISE NOTICE 'Searching neighborhood zones.';

    INSERT INTO zone_sampling_nodes(zone_id, nodes, neighborhood)
    SELECT
        zones_without_nodes.id,
        array_agg(demand_sampling_edges."from"),
        true
    FROM (
        SELECT zones_in_area.id, zones_in_area.geom
        FROM zones_in_area
        WHERE zones_in_area.id IN (
                SELECT origin_zone_id FROM selected_demand_in_area
                UNION
                SELECT destination_zone_id FROM selected_demand_in_area
            )
            AND zones_in_area.id NOT IN (SELECT zone_id FROM zone_sampling_nodes)
    ) AS zones_without_nodes
    JOIN zones
        ON st_intersects(zones.geom, zones_without_nodes.geom)
    JOIN areas
        ON areas.id = p_area_id
        AND st_intersects(zones.geom, areas.geom)
    JOIN demand_sampling_edges
        ON st_intersects(zones.geom, demand_sampling_edges.geom)
    GROUP BY zones_without_nodes.id;

    GET DIAGNOSTICS zone_count = ROW_COUNT;
    RAISE NOTICE '% zones without nodes get the nodes of their neighborhood zones.', zone_count;

    ANALYZE zone_sampling_nodes;
END;
$$;
