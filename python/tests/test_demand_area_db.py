"""
Database tests of the demand area generation: the SQL function ``get_area_for_demand`` and its Python caller.

The tests need a test database with the PostGIS extension (see ``scripts/setup_test_db.sh`` in the Road Graph Tool).
They are skipped unless the environment variable ``DARPINSTANCES_TEST_DB_CONFIG`` holds the path to a Road Graph Tool
config of that database. The tests install the SQL of both projects into the database and insert (and finally delete)
a small fixture with ids from 9100 up, so never point the variable to a database with real data.

The fixture is defined in metres of the projected SRID. All zones are squares of 100 m:

    zone 5 (0, 1500), other zone type: 1 request inside the zone (1 origin + 1 destination)

    zone 3 (0, 900): 1 origin + 1 destination, both on day 2      zone 4 (900, 900): 1 request of the other dataset

    zone 1 (0, 0): 3 origins + 3 destinations                     zone 2 (900, 0): 2 origins + 2 destinations
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
import shapely
import shapely.affinity
from shapely.geometry import MultiPolygon, box

CONFIG_ENV = "DARPINSTANCES_TEST_DB_CONFIG"

pytestmark = pytest.mark.skipif(
    CONFIG_ENV not in os.environ, reason=f"{CONFIG_ENV} is not set (path to the config of a test database)"
)

SRID = 32633
# origin of the fixture coordinates in the projected SRID (on the central meridian of the UTM zone)
X0, Y0 = 500000, 5540000

ZONE_TYPE = 9101
OTHER_ZONE_TYPE = 9102
DATASET = 9101
OTHER_DATASET = 9102
AREA = 9101
AREA_NAME_PREFIX = "demand area test"

ZONE_SIZE = 100
# zone: (min x, min y, zone type) in metres
ZONES = {
    9101: (0, 0, ZONE_TYPE),
    9102: (900, 0, ZONE_TYPE),
    9103: (0, 900, ZONE_TYPE),
    9104: (900, 900, ZONE_TYPE),
    9105: (0, 1500, OTHER_ZONE_TYPE),
}

DAY_1 = "2022-04-01 08:00:00"
DAY_2 = "2022-04-02 08:00:00"
# (id, origin zone, destination zone, origin time, dataset)
TRIPS = [
    (9101, 9101, 9102, DAY_1, DATASET),
    (9102, 9101, 9102, DAY_1, DATASET),
    (9103, 9101, 9103, DAY_2, DATASET),
    (9104, 9102, 9101, DAY_1, DATASET),
    (9105, 9102, 9101, DAY_1, DATASET),
    (9106, 9103, 9101, DAY_2, DATASET),
    (9107, 9105, 9105, DAY_1, DATASET),
    (9108, 9104, 9104, DAY_1, OTHER_DATASET),
]

BUFFER = 1000


def _zone_box(zone: int):
    min_x, min_y, _ = ZONES[zone]
    return box(min_x, min_y, min_x + ZONE_SIZE, min_y + ZONE_SIZE)


def _expected_area(*zones: int, buffer: float = BUFFER):
    """The buffered convex hull of the zones in the fixture coordinates; 8 segments per quarter circle as PostGIS"""
    return MultiPolygon([_zone_box(zone) for zone in zones]).convex_hull.buffer(buffer, quad_segs=8)


def _assert_same_area(area_wkb: bytes, expected) -> None:
    """Compares an area in the projected SRID with the expected one in the fixture coordinates"""
    area = shapely.affinity.translate(shapely.from_wkb(bytes(area_wkb)), -X0, -Y0)
    # the area went through WGS 84 and back, which moves the vertices by less than a millimetre
    assert area.symmetric_difference(expected).area < 1e-6 * expected.area


def _fixture_statements() -> list[str]:
    statements = [
        f"INSERT INTO zone_type(id, name) VALUES ({ZONE_TYPE}, 'demand area test'), ({OTHER_ZONE_TYPE}, 'other')",
        f"INSERT INTO dataset(id, name) VALUES ({DATASET}, 'demand area test'), ({OTHER_DATASET}, 'other')",
    ]
    for zone, (min_x, min_y, zone_type) in ZONES.items():
        envelope = (
            f"st_makeenvelope({X0 + min_x}, {Y0 + min_y}, {X0 + min_x + ZONE_SIZE}, {Y0 + min_y + ZONE_SIZE}, {SRID})"
        )
        statements.append(
            f"INSERT INTO zones(id, name, geom, type)"
            f" VALUES ({zone}, 'zone {zone}', st_multi(st_transform({envelope}, 4326)), {zone_type})"
        )
    for trip, origin, destination, origin_time, dataset in TRIPS:
        statements.append(
            f"INSERT INTO demand(id, origin, destination, origin_time, dataset)"
            f" VALUES ({trip}, {origin}, {destination}, '{origin_time}', {dataset})"
        )
    return statements


_CLEANUP_STATEMENTS = [
    f"DELETE FROM areas WHERE name LIKE '{AREA_NAME_PREFIX}%'",
    f"DELETE FROM demand WHERE dataset IN ({DATASET}, {OTHER_DATASET})",
    f"DELETE FROM dataset WHERE id IN ({DATASET}, {OTHER_DATASET})",
    f"DELETE FROM zones WHERE type IN ({ZONE_TYPE}, {OTHER_ZONE_TYPE})",
    f"DELETE FROM zone_type WHERE id IN ({ZONE_TYPE}, {OTHER_ZONE_TYPE})",
]


@pytest.fixture(scope="module")
def db():
    """The database with the SQL of both projects installed and the fixture inserted."""
    from roadgraphtool.config import parse_config_file
    from roadgraphtool.db import db as rgt_db, init_db

    config_path = Path(os.environ[CONFIG_ENV]).resolve()
    install_script = Path(__file__).resolve().parents[1] / "scripts" / "install_sql.py"
    subprocess.run([sys.executable, str(install_script), str(config_path)], check=True)

    init_db(parse_config_file(config_path))
    rgt_db.execute_statements(_CLEANUP_STATEMENTS)
    rgt_db.execute_statements(_fixture_statements())
    yield rgt_db
    rgt_db.execute_statements(_CLEANUP_STATEMENTS)


@pytest.fixture
def cursor(db):
    """A cursor in a transaction that is rolled back after the test."""
    cursor = db.get_new_cursor()
    yield cursor
    cursor.connection.rollback()
    cursor.close()


_CASTS = {
    "srid_plain": "integer",
    "dataset_ids": "smallint[]",
    "zone_types": "smallint[]",
    "buffer_meters": "smallint",
    "min_requests_in_zone": "smallint",
    "datetime_min": "timestamp",
    "datetime_max": "timestamp",
    "max_distance_from_center_point_meters": "smallint",
}


def _get_area_for_demand(cursor, center: tuple[float, float] | None = None, **arguments) -> bytes:
    """Calls the SQL function and returns the area in the projected SRID as WKB"""
    parameters = {"srid_plain": SRID, "dataset_ids": [DATASET], "zone_types": [ZONE_TYPE], **arguments}
    call_arguments = [f"{name} => CAST(%({name})s AS {_CASTS[name]})" for name in parameters]
    if center is not None:
        call_arguments.append(f"center_point => st_setsrid(st_makepoint({X0 + center[0]}, {Y0 + center[1]}), {SRID})")
    cursor.execute(
        f"SELECT st_asbinary(st_transform(get_area_for_demand({', '.join(call_arguments)}), {SRID}))", parameters
    )
    return cursor.fetchone()[0]


def test_all_zones_with_demand(cursor):
    area = _get_area_for_demand(cursor)

    # not the zone without requests of the dataset (9104) and the zone of another type (9105)
    _assert_same_area(area, _expected_area(9101, 9102, 9103))


def test_result_is_wgs84_multipolygon(cursor):
    cursor.execute(
        "SELECT st_srid(area), geometrytype(area) FROM get_area_for_demand(%s, %s::smallint[], %s::smallint[]) AS area",
        (SRID, [DATASET], [ZONE_TYPE]),
    )

    assert cursor.fetchone() == (4326, "MULTIPOLYGON")


def test_buffer(cursor):
    area = _get_area_for_demand(cursor, buffer_meters=250)

    _assert_same_area(area, _expected_area(9101, 9102, 9103, buffer=250))


@pytest.mark.parametrize(
    "min_requests, zones",
    [
        # zone 9103 has 1 origin + 1 destination
        (2, (9101, 9102, 9103)),
        (3, (9101, 9102)),
        # zone 9102 has 2 origins + 2 destinations: the equal counts must be summed, not merged
        (4, (9101, 9102)),
        (5, (9101,)),
        (6, (9101,)),
    ],
)
def test_min_requests_in_zone(cursor, min_requests, zones):
    area = _get_area_for_demand(cursor, min_requests_in_zone=min_requests)

    _assert_same_area(area, _expected_area(*zones))


def test_no_zone_with_enough_requests_is_rejected(cursor):
    import psycopg2.errors

    with pytest.raises(psycopg2.errors.RaiseException, match="No zone of types"):
        _get_area_for_demand(cursor, min_requests_in_zone=7)


def test_time_window(cursor):
    area = _get_area_for_demand(cursor, datetime_min="2022-04-01 00:00:00", datetime_max="2022-04-01 23:59:59")

    # the requests of zone 9103 are on the next day
    _assert_same_area(area, _expected_area(9101, 9102))


def test_zone_types(cursor):
    area = _get_area_for_demand(cursor, zone_types=[ZONE_TYPE, OTHER_ZONE_TYPE])

    _assert_same_area(area, _expected_area(9101, 9102, 9103, 9105))


def test_more_datasets(cursor):
    area = _get_area_for_demand(cursor, dataset_ids=[DATASET, OTHER_DATASET])

    _assert_same_area(area, _expected_area(9101, 9102, 9103, 9104))


def test_center_point_keeps_zone_type_filter(cursor):
    # zone 9105 of the other type is 1450 m from the center point
    area = _get_area_for_demand(cursor, center=(50, 50), max_distance_from_center_point_meters=2000)

    _assert_same_area(area, _expected_area(9101, 9102, 9103))


def test_center_point_distance(cursor):
    # zones 9102 and 9103 are 850 m from the center point
    area = _get_area_for_demand(cursor, center=(50, 50), max_distance_from_center_point_meters=800)

    _assert_same_area(area, _expected_area(9101))


def test_can_run_twice_in_one_transaction(cursor):
    first = _get_area_for_demand(cursor)
    second = _get_area_for_demand(cursor)

    assert bytes(first) == bytes(second)


def _parameters(**changes) -> dict:
    parameters = {
        "name": f"{AREA_NAME_PREFIX} {len(changes)}",
        "description": "test",
        "area_id": None,
        "srid": SRID,
        "demand_datasets": [DATASET],
        "zone_types": [ZONE_TYPE],
        "buffer_meters": BUFFER,
        "min_requests_in_zone": 1,
        "max_distance_from_center_point_meters": 10000,
        "start_time": None,
        "end_time": None,
        "center_longitude": None,
        "center_latitude": None,
    }
    parameters.update(changes)
    return parameters


def _inserted_area(db, area_id: int):
    rows = db.execute_sql_and_fetch_all_rows(
        f"SELECT name, description, st_asbinary(st_transform(geom, {SRID})) FROM areas WHERE id = {area_id}"
    )
    assert len(rows) == 1
    return rows[0]


def test_python_caller_with_area_id(db):
    from darpinstances.instance_generation.demand_area import insert_demand_area

    area_id = insert_demand_area(_parameters(area_id=AREA))

    assert area_id == AREA
    name, description, geom = _inserted_area(db, AREA)
    assert name == f"{AREA_NAME_PREFIX} 1"
    assert description == "test"
    _assert_same_area(geom, _expected_area(9101, 9102, 9103))


def test_python_caller_with_optional_parameters(db):
    from darpinstances.instance_generation.demand_area import insert_demand_area

    longitude, latitude = db.execute_sql_and_fetch_all_rows(
        f"SELECT st_x(point), st_y(point)"
        f" FROM st_transform(st_setsrid(st_makepoint({X0 + 50}, {Y0 + 50}), {SRID}), 4326) AS point"
    )[0]

    area_id = insert_demand_area(
        _parameters(
            buffer_meters=250,
            start_time="2022-04-01 00:00:00",
            end_time="2022-04-02 23:59:59",
            center_longitude=longitude,
            center_latitude=latitude,
            max_distance_from_center_point_meters=870,
        )
    )

    # the id is generated by the database
    assert area_id != AREA
    # zones 9102 and 9103 are 850 m from the center point, zone 9104 is 1202 m from it
    _assert_same_area(_inserted_area(db, area_id)[2], _expected_area(9101, 9102, 9103, buffer=250))


def test_procedure_inserts_area(cursor):
    cursor.execute(
        "CALL generate_area_for_demand(%s, %s, %s::smallint[], %s::smallint[])",
        (AREA_NAME_PREFIX, SRID, [DATASET], [ZONE_TYPE]),
    )
    cursor.execute(
        f"SELECT st_asbinary(st_transform(geom, {SRID})) FROM areas WHERE name = %s",
        (f"instance area: {AREA_NAME_PREFIX}",),
    )

    rows = cursor.fetchall()
    assert len(rows) == 1
    _assert_same_area(rows[0][0], _expected_area(9101, 9102, 9103))
