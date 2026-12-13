"""
Database tests of the request position sampling: the SQL procedure ``generate_demand_positions``.

They use the test database and the fixture of ``test_speed_factor_db`` (see there for the requirements and the
layout of the zones). A position in a zone is sampled from the start nodes of the edges that intersect the zone,
except the edges starting in a node that is only on a motorway (n8).
"""
import psycopg2
import pytest

from test_speed_factor_db import AREA, DATASET, ZONE_TYPE, _rectangle, cursor, db, pytestmark  # noqa: F401

LOCATION_SET = 9001

# zone: the nodes its positions are sampled from
ZONE_NODES = {
    9001: {9001, 9002, 9003, 9004, 9005},  # n5: the edge n5 -> n2 intersects the zone
    9002: {9002, 9005, 9006, 9007, 9009},
    9003: {9007, 9009, 9010},
}
# a zone without edges that touches zone 1
NEIGHBOR_ZONE = 9005
NEIGHBOR_TRIP = 9011


@pytest.fixture
def location_set(cursor):
    cursor.execute("INSERT INTO trip_location_sets(id, description) VALUES (%s, 'sampling test')", (LOCATION_SET,))
    return LOCATION_SET


def _generate_demand_positions(cursor, location_set, **arguments):
    parameters = {
        "p_area_id": AREA, "p_demand_dataset_ids": [DATASET], "p_trip_location_set_id": location_set,
        "p_zone_types": [ZONE_TYPE], **arguments,
    }
    casts = {
        "p_area_id": "smallint", "p_demand_dataset_ids": "integer[]", "p_zone_types": "smallint[]",
        "p_ignored_zones": "bigint[]", "p_start_time": "timestamp", "p_end_time": "timestamp",
    }
    call_arguments = ", ".join(
        f"{name} => CAST(%({name})s AS {casts[name]})" if name in casts else f"{name} => %({name})s"
        for name in parameters
    )
    cursor.execute(f"CALL generate_demand_positions({call_arguments})", parameters)


def _sampled_positions(cursor, location_set) -> dict:
    """request id -> (origin zone, destination zone, origin node, destination node)"""
    cursor.execute(
        "SELECT demand.id, demand.origin, demand.destination, trip_locations.origin, trip_locations.destination"
        " FROM trip_locations JOIN demand ON demand.id = trip_locations.request_id WHERE trip_locations.set = %s",
        (location_set,),
    )
    return {row[0]: row[1:] for row in cursor.fetchall()}


def _add_zones_without_edges(cursor, count: int):
    """Small zones without edges, so that a zone without nodes stays below the threshold of 10 % of the zones."""
    for index in range(count):
        cursor.execute(
            f"INSERT INTO zones(id, name, geom, type)"
            f" VALUES (%s, 'empty', {_rectangle(500 + 20 * index, 540, 510 + 20 * index, 550)}, %s)",
            (9100 + index, ZONE_TYPE),
        )


def test_positions_are_sampled_from_the_nodes_of_the_zones(cursor, location_set):
    # without the trip to the zone without nodes
    _generate_demand_positions(cursor, location_set, p_ignored_zones=[9004])

    positions = _sampled_positions(cursor, location_set)
    # all trips of the dataset but 9007 (ignored zone); 9010 is in another dataset
    assert set(positions) == {9001, 9002, 9003, 9004, 9005, 9006, 9008, 9009}
    for origin_zone, destination_zone, origin_node, destination_node in positions.values():
        assert origin_node in ZONE_NODES[origin_zone]
        assert destination_node in ZONE_NODES[destination_zone]


def test_all_nodes_of_a_zone_are_sampled(cursor, location_set):
    # 400 trips from zone 1 to zone 3: missing one of the 5 or 3 nodes has a negligible probability
    cursor.execute(
        "INSERT INTO demand(id, origin, destination, origin_time, dataset)"
        " SELECT 9100 + i, 9001, 9003, '2022-05-01 08:00:00', %s FROM generate_series(1, 400) AS i",
        (DATASET,),
    )
    _generate_demand_positions(
        cursor, location_set, p_start_time="2022-05-01 00:00:00", p_end_time="2022-05-01 23:59:59"
    )

    positions = _sampled_positions(cursor, location_set)
    assert len(positions) == 400
    assert {position[2] for position in positions.values()} == ZONE_NODES[9001]
    assert {position[3] for position in positions.values()} == ZONE_NODES[9003]
    # the origin and the destination are sampled independently
    assert len({position[2:] for position in positions.values()}) > 5


def test_time_filter(cursor, location_set):
    _generate_demand_positions(
        cursor, location_set, p_start_time="2022-04-02 00:00:00", p_end_time="2022-04-02 23:59:59"
    )

    assert set(_sampled_positions(cursor, location_set)) == {9004}


def test_zone_without_nodes_uses_its_neighborhood(cursor, location_set):
    cursor.execute(
        f"INSERT INTO zones(id, name, geom, type) VALUES (%s, 'neighbor', {_rectangle(0, -90, 400, 0)}, %s)",
        (NEIGHBOR_ZONE, ZONE_TYPE),
    )
    _add_zones_without_edges(cursor, 6)
    cursor.execute(
        "INSERT INTO demand(id, origin, destination, origin_time, dataset)"
        " VALUES (%s, %s, 9002, '2022-04-01 08:00:00', %s)",
        (NEIGHBOR_TRIP, NEIGHBOR_ZONE, DATASET),
    )
    _generate_demand_positions(cursor, location_set, p_ignored_zones=[9004])

    positions = _sampled_positions(cursor, location_set)
    assert len(positions) == 9
    origin_zone, destination_zone, origin_node, destination_node = positions[NEIGHBOR_TRIP]
    # the nodes of zone 1, the only zone that intersects the zone without nodes
    assert origin_node in ZONE_NODES[9001]
    assert destination_node in ZONE_NODES[9002]


def test_requests_without_nodes_in_neighborhood_are_left_out(cursor, location_set):
    _add_zones_without_edges(cursor, 6)
    # 39 more trips, so that the trip to the zone without nodes (9007) is below the threshold of 5 % of the requests
    cursor.execute(
        "INSERT INTO demand(id, origin, destination, origin_time, dataset)"
        " SELECT 9100 + i, 9001, 9002, '2022-04-01 08:00:00', %s FROM generate_series(1, 39) AS i",
        (DATASET,),
    )
    _generate_demand_positions(cursor, location_set)

    positions = _sampled_positions(cursor, location_set)
    assert len(positions) == 9 + 39 - 1
    assert 9007 not in positions


def test_too_many_zones_without_nodes_fail(cursor, location_set):
    # zone 9004 is 1 of the 4 zones, above the threshold of 10 %
    with pytest.raises(psycopg2.errors.RaiseException, match="Joining zones to nodes failed"):
        _generate_demand_positions(cursor, location_set)


def test_too_many_requests_without_nodes_fail(cursor, location_set):
    _add_zones_without_edges(cursor, 6)
    # the trip to zone 9004 is 1 of the 9 requests, above the threshold of 5 %
    with pytest.raises(psycopg2.errors.RaiseException, match="Joining failed even for neighborhood zones"):
        _generate_demand_positions(cursor, location_set)


def test_existing_positions_fail(cursor, location_set):
    _generate_demand_positions(cursor, location_set, p_ignored_zones=[9004])
    with pytest.raises(psycopg2.errors.RaiseException, match="trip_locations rows already exist"):
        _generate_demand_positions(cursor, location_set, p_ignored_zones=[9004])
