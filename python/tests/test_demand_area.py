"""
Tests for the configuration handling of the demand area generation step (no database needed).
"""
from types import SimpleNamespace

import pytest

from darpinstances.instance_generation.demand_area import DEFAULT_DESCRIPTION, build_demand_area_parameters


def test_defaults_and_top_level_area():
    config = SimpleNamespace(area_id=19, srid=26916)
    demand_area_generation = SimpleNamespace(activated=True, name="Chicago", demand_datasets=[1], zone_types=[1, 3])

    parameters = build_demand_area_parameters(config, demand_area_generation)

    assert parameters == {
        "name": "Chicago",
        "description": DEFAULT_DESCRIPTION,
        "area_id": 19,
        "srid": 26916,
        "demand_datasets": [1],
        "zone_types": [1, 3],
        "buffer_meters": 1000,
        "min_requests_in_zone": 1,
        "max_distance_from_center_point_meters": 10000,
        "start_time": None,
        "end_time": None,
        "center_longitude": None,
        "center_latitude": None,
    }


def test_step_values_override_defaults():
    config = SimpleNamespace(area_id=19, srid=26916)
    demand_area_generation = SimpleNamespace(
        name="Chicago",
        description="Chicago demand of 2022-04",
        area_id=20,
        demand_datasets=1,
        zone_types=3,
        buffer_meters=5000,
        min_requests_in_zone=20,
        start_time="2022-04-01 00:00:00",
        end_time="2022-04-30 23:59:59",
        center_point=SimpleNamespace(longitude=-87.63, latitude=41.88),
        max_distance_from_center_point_meters=30000,
    )

    parameters = build_demand_area_parameters(config, demand_area_generation)

    assert parameters == {
        "name": "Chicago",
        "description": "Chicago demand of 2022-04",
        "area_id": 20,
        "srid": 26916,
        "demand_datasets": [1],
        "zone_types": [3],
        "buffer_meters": 5000,
        "min_requests_in_zone": 20,
        "max_distance_from_center_point_meters": 30000,
        "start_time": "2022-04-01 00:00:00",
        "end_time": "2022-04-30 23:59:59",
        "center_longitude": -87.63,
        "center_latitude": 41.88,
    }


def test_area_id_is_optional():
    config = SimpleNamespace(srid=26916)
    demand_area_generation = SimpleNamespace(name="Chicago", demand_datasets=[1], zone_types=[1])

    assert build_demand_area_parameters(config, demand_area_generation)["area_id"] is None


@pytest.mark.parametrize(
    "config, changes, message",
    [
        (SimpleNamespace(srid=26916), {"name": None}, "missing required field: name"),
        (SimpleNamespace(), {}, "top-level srid is not set"),
        (SimpleNamespace(srid=26916), {"demand_datasets": []}, "missing required field: demand_datasets"),
        (SimpleNamespace(srid=26916), {"zone_types": None}, "missing required field: zone_types"),
        (SimpleNamespace(srid=26916), {"buffer_meters": 40000}, "buffer_meters must be between 0 and 32767"),
        (SimpleNamespace(srid=26916), {"min_requests_in_zone": 0}, "min_requests_in_zone must be between 1 and 32767"),
        (
            SimpleNamespace(srid=26916),
            {"center_point": SimpleNamespace(longitude=-87.63)},
            "center_point is missing required field: latitude",
        ),
    ],
)
def test_invalid_configuration_is_rejected(config, changes, message):
    values = {"name": "Chicago", "demand_datasets": [1], "zone_types": [1], **changes}

    with pytest.raises(ValueError, match=message):
        build_demand_area_parameters(config, SimpleNamespace(**values))
