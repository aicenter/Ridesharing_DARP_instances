"""
Generation of an area that covers the demand (the ``demand_area_generation`` pipeline step).

The area is the convex hull of the zones with demand, enlarged by a buffer. It is computed in the database by the SQL
function ``get_area_for_demand`` and inserted into the table ``areas``, so that the following steps (road network
import, contraction, ...) can use it.
"""
import logging
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

DEFAULT_DESCRIPTION = "Buffered convex hull of the zones with demand"

# the SQL parameters are smallint
_MAX_SMALLINT = 32767

# config key: default
_SMALLINT_DEFAULTS = {
    "buffer_meters": 1000,
    "min_requests_in_zone": 1,
    "max_distance_from_center_point_meters": 10000,
}

# SQL parameter: (key in the parameters, SQL expression of the value); only the parameters with a value are passed, the
# others keep the defaults of the SQL function
_OPTIONAL_SQL_ARGUMENTS = {
    "datetime_min": ("start_time", "CAST(:start_time AS timestamp)"),
    "datetime_max": ("end_time", "CAST(:end_time AS timestamp)"),
    "center_point": (
        "center_longitude",
        "st_transform(st_setsrid(st_makepoint(:center_longitude, :center_latitude), 4326), CAST(:srid AS integer))",
    ),
}


def _to_int_list(value) -> Optional[List[int]]:
    if value is None:
        return None
    if isinstance(value, int):
        return [value]
    values = [int(item) for item in value]
    if len(values) == 0:
        return None
    return values


def build_demand_area_parameters(config: SimpleNamespace, demand_area_generation: SimpleNamespace) -> Dict[str, Any]:
    """
    Parameters of the area generation from the pipeline config.

    :param config: the whole pipeline config (top-level ``area_id`` and ``srid``)
    :param demand_area_generation: the ``demand_area_generation`` section of the config
    """
    name = getattr(demand_area_generation, "name", None)
    if not name:
        raise ValueError("demand_area_generation is activated but missing required field: name")

    srid = getattr(config, "srid", None)
    if srid is None:
        raise ValueError("demand_area_generation is activated but the top-level srid is not set.")

    area_id = getattr(demand_area_generation, "area_id", None)
    if area_id is None:
        area_id = getattr(config, "area_id", None)

    parameters = {
        "name": str(name),
        "description": str(getattr(demand_area_generation, "description", DEFAULT_DESCRIPTION)),
        "area_id": None if area_id is None else int(area_id),
        "srid": int(srid),
    }

    for key in ("demand_datasets", "zone_types"):
        values = _to_int_list(getattr(demand_area_generation, key, None))
        if values is None:
            raise ValueError(f"demand_area_generation is activated but missing required field: {key}")
        parameters[key] = values

    for key, default in _SMALLINT_DEFAULTS.items():
        value = int(getattr(demand_area_generation, key, default))
        minimum = 1 if key == "min_requests_in_zone" else 0
        if not minimum <= value <= _MAX_SMALLINT:
            raise ValueError(
                f"demand_area_generation.{key} must be between {minimum} and {_MAX_SMALLINT}, got {value}"
            )
        parameters[key] = value

    parameters["start_time"] = getattr(demand_area_generation, "start_time", None)
    parameters["end_time"] = getattr(demand_area_generation, "end_time", None)

    center_point = getattr(demand_area_generation, "center_point", None)
    if center_point is None:
        parameters["center_longitude"] = None
        parameters["center_latitude"] = None
    else:
        for key in ("longitude", "latitude"):
            if not hasattr(center_point, key):
                raise ValueError(f"demand_area_generation.center_point is missing required field: {key}")
            parameters[f"center_{key}"] = float(getattr(center_point, key))
    return parameters


def insert_demand_area(parameters: Dict[str, Any]) -> int:
    """
    Computes the area by the SQL function ``get_area_for_demand`` and inserts it into the table ``areas`` (by the Road
    Graph Tool SQL function ``insert_area``) in the schema the database is configured with.

    :return: id of the inserted area
    """
    from roadgraphtool.db import db

    arguments = [
        "srid_plain => CAST(:srid AS integer)",
        "dataset_ids => CAST(:demand_datasets AS smallint[])",
        "zone_types => CAST(:zone_types AS smallint[])",
        "buffer_meters => CAST(:buffer_meters AS smallint)",
        "min_requests_in_zone => CAST(:min_requests_in_zone AS smallint)",
        "max_distance_from_center_point_meters => CAST(:max_distance_from_center_point_meters AS smallint)",
    ]
    for sql_name, (key, expression) in _OPTIONAL_SQL_ARGUMENTS.items():
        if parameters[key] is not None:
            arguments.append(f"{sql_name} => {expression}")
    sql = f"""
        SELECT insert_area(
            name => CAST(:name AS varchar),
            geom_json => CAST(st_asgeojson(get_area_for_demand({", ".join(arguments)}), 15) AS json),
            area_id => CAST(:area_id AS integer),
            description => CAST(:description AS varchar)
        )
    """
    rows = db.execute_sql_and_fetch_all_rows(sql, parameters)
    return int(rows[0][0])


def generate_demand_area(config: SimpleNamespace, demand_area_generation: SimpleNamespace) -> int:
    """
    Generates the area around the demand configured in the ``demand_area_generation`` section and inserts it into
    the database.

    :return: id of the inserted area
    """
    parameters = build_demand_area_parameters(config, demand_area_generation)
    area_id = insert_demand_area(parameters)
    logging.info(
        "Area '%s' inserted with id %d: convex hull of the zones with demand with a %d m buffer",
        parameters["name"],
        area_id,
        parameters["buffer_meters"],
    )
    return area_id
