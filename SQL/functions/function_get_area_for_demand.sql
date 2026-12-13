------------------------------------------------------------------------------------------------------------------------
-- Function: get_area_for_demand
-- Description: Computes an area that covers the demand: the convex hull of the zones with demand, enlarged by a
--      buffer. Unlike an administrative boundary, such an area is convex and wider than the demand, so it also
--      contains the roads needed to travel between the zones.
-- Parameters:
--      - srid_plain: SRID of the projected coordinate system used for the hull, the buffer and the distances
--      - dataset_ids: demand datasets
--      - zone_types: types of the zones to consider
--      - buffer_meters: width of the buffer around the convex hull
--      - min_requests_in_zone: a zone is used if at least this many requests of the selected demand start or end
--          in it. A request that both starts and ends in the zone counts twice.
--      - datetime_min, datetime_max: limits of the request origin time (inclusive)
--      - center_point: if set, only the zones within max_distance_from_center_point_meters from this point are
--          considered. The point has to be in the srid_plain coordinates.
--      - max_distance_from_center_point_meters: see center_point
-- Returns: the area in WGS 84 (SRID 4326): geometry(MultiPolygon)
-- Required tables: zones, demand, dataset
-- Affected tables: None
------------------------------------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION get_area_for_demand(
	IN srid_plain integer,
	IN dataset_ids smallint[],
	IN zone_types smallint[],
	IN buffer_meters smallint = 1000,
	IN min_requests_in_zone smallint = 1,
	IN datetime_min timestamp = '2000-01-01 00:00:00',
	IN datetime_max timestamp = '2100-01-01 00:00:00',
	IN center_point geometry = NULL,
	IN max_distance_from_center_point_meters smallint = 10000
)
RETURNS geometry
LANGUAGE plpgsql
AS
$$
DECLARE
	target_area geometry;
	active_zone_count bigint;
BEGIN
	IF center_point IS NULL THEN
		RAISE NOTICE 'Filtering zones of types %', zone_types;
	ELSE
		RAISE NOTICE 'Filtering zones of types % within a % distance from: %',
			zone_types, max_distance_from_center_point_meters, st_astext(center_point);
	END IF;

	DROP TABLE IF EXISTS filtered_zones;
	CREATE TEMPORARY TABLE filtered_zones AS
	SELECT *
	FROM zones
	WHERE
		type = ANY(zone_types)
		AND (
			center_point IS NULL
			OR st_distance(center_point, st_transform(geom, srid_plain)) <= max_distance_from_center_point_meters
		);
	CREATE INDEX filtered_zones_geom_idx ON filtered_zones(id);
	RAISE NOTICE 'Filtered zones count: %', (SELECT count(1) FROM filtered_zones);

	RAISE NOTICE 'Generating area around filtered zones with at least % request origins and destinations. The requests
		need to satisfy the following conditions:
			datetime between % and %,
			dataset one of the: %
		The buffer is set to % m', min_requests_in_zone, datetime_min, datetime_max,
			ARRAY(SELECT name FROM dataset WHERE id = ANY(dataset_ids) ORDER BY id), buffer_meters;

	SELECT
		count(1),
		st_multi(st_transform(st_buffer(st_convexhull(st_collect(st_transform(geom, srid_plain))), buffer_meters), 4326))
	INTO active_zone_count, target_area
	FROM filtered_zones
	WHERE
		(
			SELECT count(1)
			FROM demand
			WHERE
				dataset = ANY(dataset_ids)
				AND demand.origin = filtered_zones.id
				AND origin_time BETWEEN datetime_min AND datetime_max
		) + (
			SELECT count(1)
			FROM demand
			WHERE
				dataset = ANY(dataset_ids)
				AND demand.destination = filtered_zones.id
				AND origin_time BETWEEN datetime_min AND datetime_max
		) >= min_requests_in_zone;

	DROP TABLE filtered_zones;

	IF active_zone_count = 0 THEN
		RAISE EXCEPTION 'No zone of types % has at least % request origins and destinations of the selected demand',
			zone_types, min_requests_in_zone;
	END IF;
	RAISE NOTICE 'Area generated around % zones', active_zone_count;

	RETURN target_area;
END;
$$;
