DARP instances SQL add-on (demand / zones / trips)

Prerequisite: apply the road-graph-tool database schema first: run road-graph-tool/python/scripts/install_sql.py with your config)

Then apply this repository, in order:

  1. `tables/*.sql` — lexicographic order (`01_ … 11_`)
  2. `functions/*.sql`
  3. `procedures/*.sql`

# Procedures

## generate_demand_positions

Samples origin and destination network nodes for selected demand requests and inserts them into `trip_locations`.

Example with an existing location set:

```sql
CALL generate_demand_positions(
    p_area_id => 1,
    p_demand_dataset_ids => ARRAY[2, 3, 4, 5],
    p_trip_location_set_id => 1,
    p_start_time => '2022-03-11 18:00:00',
    p_end_time => '2022-03-11 18:59:59',
    p_zone_types => ARRAY[2]::smallint[],
    p_ignored_zones => ARRAY[1, 264, 265]::bigint[]
);
```

Example creating a new location set:

```sql
CALL generate_demand_positions(
    p_area_id => 1,
    p_demand_dataset_ids => ARRAY[2, 3, 4, 5],
    p_trip_location_set_description => 'NYC Friday evening demand positions',
    p_zone_types => ARRAY[2]::smallint[]
);
```

The nodes are computed once per zone, not per request: a position in a zone is sampled uniformly from the road edges that intersect the zone (motorways and trunk roads excluded) and is the start node of the sampled edge. A zone that no edge intersects uses the edges of its neighborhood, i.e., of all zones that intersect both the zone and the area. Each request then gets a random node of its origin zone and one of its destination zone.

Validation failures raise exceptions, so the current transaction is aborted and rolled back. Requests whose origin or destination zone is outside the selected area are ignored. The procedure fails if more than 10 % of the zones in the area are used zones without edges, or if more than 5 % of the in-area requests have a zone without edges even in its neighborhood; below that limit, such requests are left without positions.

## generate_trip_times

Samples request times for demand rows that already have sampled positions in a selected `trip_location_sets` entry and inserts them into `trip_times`.

Example with an existing time set:

```sql
CALL generate_trip_times(
    p_trip_location_set_id => 1,
    p_trip_time_set_id => 1,
    p_demand_dataset_ids => ARRAY[2, 3, 4, 5],
    p_time_mode => 'around_origin_time',
    p_filter_start_time => '2022-03-11 18:00:00',
    p_filter_end_time => '2022-03-11 18:59:59',
    p_distribution => 'uniform',
    p_time_resolution_minutes => 60
);
```

Example creating a new time set with a truncated normal distribution:

```sql
CALL generate_trip_times(
    p_trip_location_set_id => 1,
    p_trip_time_set_description => 'NYC Friday evening sampled request times',
    p_time_mode => 'around_origin_time',
    p_distribution => 'truncated_normal',
    p_time_resolution_minutes => 60,
    p_std_dev_minutes => 10
);
```

Example for demand rows without `origin_time`, sampling inside an absolute interval:

```sql
CALL generate_trip_times(
    p_trip_location_set_id => 1,
    p_trip_time_set_description => 'Generated Friday evening request times',
    p_demand_dataset_ids => ARRAY[7],
    p_time_mode => 'between_times',
    p_sample_start_time => '2022-03-11 18:00:00',
    p_sample_end_time => '2022-03-11 18:59:59',
    p_distribution => 'uniform'
);
```

Supported modes are `around_origin_time` and `between_times`. In `around_origin_time` mode, both distributions sample around `demand.origin_time` inside a window of `p_time_resolution_minutes`; for example, a 60-minute resolution samples within plus/minus 30 minutes. In `between_times` mode, both distributions sample inside `[p_sample_start_time, p_sample_end_time]`; `truncated_normal` is centered on the midpoint of that interval. When `p_std_dev_minutes` is omitted for `truncated_normal`, it defaults to one sixth of the active sampling window. `p_filter_start_time` and `p_filter_end_time` only select demand rows by `demand.origin_time`; they are separate from the sampling bounds.

# Functions

## compute_speed_factor

Calibrates one speed factor for an area: the multiplier of the edge speeds (Road Graph Tool `dm_generator.speed_factor`) with which the travel times on the road network match the recorded trip durations of the selected demand in total. The network travel time of a trip is the travel time between the representative nodes of its origin and destination zones, computed by pgRouting (`pgr_dijkstraCost`) with the speeds stored in `edges`. The method is described in the section "Speed calibration" of the [main README](../README.md).

```sql
SELECT *
FROM compute_speed_factor(
    p_area_id => 4::smallint,
    p_area_srid => 32618,
    p_demand_dataset_ids => ARRAY[2, 3, 4, 5],
    p_start_time => '2022-04-01 00:00:00',
    p_end_time => '2022-05-01 00:00:00',
    p_zone_types => ARRAY[2]::smallint[]
);
```

The optional parameters `p_min_duration` and `p_max_duration` (intervals, default 1 minute and 3 hours) limit the recorded trip duration, and `p_min_ratio` and `p_max_ratio` (default 0.5 and 10) limit the ratio of the recorded duration to the network travel time.

The function returns one row: `speed_factor`, the numbers of trips (`trips_total` is the sum of `trips_used`, `trips_without_duration`, `trips_intra_zone`, `trips_zone_without_nodes` and `trips_filtered`), the number of zone pairs of the used trips (`zone_pairs`), and the mean and median ratio of the recorded duration to the network travel time (`mean_ratio`, `median_ratio`).

It raises an exception if the area has no edges, if some edges have no speed, or if no trip can be used.

## get_area_for_demand

Returns an area that covers the selected demand: the convex hull of the zones with demand, enlarged by a buffer, as a multipolygon in WGS 84. It is used by the `demand_area_generation` pipeline step, see the section "Demand area generation" of the [main README](../README.md).

```sql
SELECT get_area_for_demand(
    srid_plain => 26916,
    dataset_ids => ARRAY[1]::smallint[],
    zone_types => ARRAY[1, 3]::smallint[],
    buffer_meters => 2000::smallint,
    min_requests_in_zone => 20::smallint,
    datetime_min => '2022-04-01 00:00:00',
    datetime_max => '2022-04-30 23:59:59'
);
```

Only the first three parameters are required. A zone is used if it has one of the `zone_types` and at least `min_requests_in_zone` (default 1) request origins and destinations of the selected demand (`dataset_ids`, `origin_time` between `datetime_min` and `datetime_max`, both inclusive). The hull and the buffer (`buffer_meters`, default 1000) are computed in the projected coordinate system `srid_plain`. With the optional `center_point` (a point in `srid_plain`), only the zones up to `max_distance_from_center_point_meters` (default 10000) from the point are used.

It raises an exception if no zone has enough requests.

The procedure `generate_area_for_demand` has the same parameters preceded by `area_name` and inserts the area into the `areas` table with a generated id.

## select_zone_representative_nodes

Returns the representative road network node of each zone in the temporary table `zones_in_area` (`zone_id`, `zone_type`, `node_id`, `in_circle`). It is used by `compute_speed_factor`. To inspect the representatives on their own, create the temporary tables first, in one transaction:

```sql
BEGIN;
CALL create_demand_sampling_edges(4::smallint);
CALL create_selected_demand(ARRAY[2, 3, 4, 5]);
CALL create_zones_in_area(4::smallint, ARRAY[2]::smallint[]);
SELECT * FROM select_zone_representative_nodes(4::smallint, 32618);
COMMIT;
```

# address_block

Column | Type | Required | Description
------- | ------ | ------ | ------------
`id` | integer | Yes | Unique identifier for the address block
`name` | character varying | No | Optional label
`centroid` | geometry(Point, 4326) | Yes | Representative point for the block (WGS 84)


# dataset

Column | Type | Required | Description
------- | ------ | ------ | ------------
`id` | integer | Yes | Unique identifier for the dataset (default from `dataset_id_seq`)
`name` | character varying | No | Name of the dataset
`description` | character varying | No | Description of the dataset
`area` | integer | No | Area identifier


# demand

Column | Type | Required | Description
------- | ------ | ------ | ------------
`id` | integer | Yes | Unique identifier for the trip request (default from `demand_id_seq`)
`origin` | bigint | Yes | Origin zone id (`zones.id`); the sampled origin nodes are in `trip_locations`
`destination` | bigint | Yes | Destination zone id (`zones.id`); the sampled destination nodes are in `trip_locations`
`origin_time` | timestamp without time zone | No | Request start time, if known
`dataset` | integer | Yes | Foreign key to `dataset.id`
`passenger_count` | smallint | No | Number of passengers (default 1)
`destination_time` | timestamp without time zone | No | Request end / arrival time, if known
`source_id` | bigint | No | External source identifier; with `dataset` forms a unique pair when both set



# positions_view (view)

Columns exposed by the view (not a base table). Joins `trip_locations` to `nodes` for origin and destination geometries.

Column | Type | Required | Description
------- | ------ | ------ | ------------
`request_id` | integer | Yes | Demand request id (`demand.id`)
`set` | integer | Yes | Trip location set id (`trip_location_sets.id`)
`origin` | geometry | Yes | Origin node geometry (`nodes.geom`)
`destination` | geometry | Yes | Destination node geometry (`nodes.geom`)

# schema_info

Column | Type | Required | Description
------- | ------ | ------ | ------------
`version` | integer | Yes | Schema or data version key (primary key)

# trip_location_sets

Column | Type | Required | Description
------- | ------ | ------ | ------------
`id` | integer | Yes | Unique identifier for the location set (default from `trip_location_sets_id_seq`)
`description` | character varying | Yes | Human-readable label for this set of alternate OD pairs

# trip_locations

Column | Type | Required | Description
------- | ------ | ------ | ------------
`request_id` | integer | Yes | Foreign key to `demand.id`
`origin` | bigint | Yes | Origin node id (`nodes.id`)
`destination` | bigint | Yes | Destination node id (`nodes.id`)
`set` | integer | Yes | Foreign key to `trip_location_sets.id`; with `request_id` forms the primary key

# trip_time_sets

Column | Type | Required | Description
------- | ------ | ------ | ------------
`id` | integer | Yes | Unique identifier for the time set (default from `trip_time_sets_id_seq`)
`description` | character varying | No | Optional label for this collection of trip times

# trip_times

Column | Type | Required | Description
------- | ------ | ------ | ------------
`request_id` | integer | Yes | Foreign key to `demand.id`; with `set` forms the primary key
`time` | timestamp without time zone | Yes | Sampled or assigned trip time for the request
`set` | integer | Yes | Foreign key to `trip_time_sets.id`

# zone_type

Column | Type | Required | Description
------- | ------ | ------ | ------------
`id` | smallint | Yes | Zone category id (default from `"zone level_id_seq"`)
`name` | character varying | Yes | Category name

# zones

Column | Type | Required | Description
------- | ------ | ------ | ------------
`id` | bigint | Yes | Zone identifier (part of primary key with `type`)
`name` | character varying | No | Optional zone label
`geom` | geometry(MultiPolygon, 4326) | Yes | Zone boundary (WGS 84)
`type` | smallint | Yes | Foreign key to `zone_type.id` (part of primary key with `id`)
