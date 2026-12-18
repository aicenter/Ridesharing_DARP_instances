"""
HDF format of solutions and plan lists.

The HDF format stores the same data as the JSON solution format (``JSON/solution.schema.json``) in tables, which makes
the files of large solutions tens of times smaller and faster to read. The layout is described in the README, section
"Solution file in the HDF format".

- :func:`load_solution_data` loads a solution file of either format as the dictionary of the JSON format,
- :func:`load_solution_tables` gives the tables of an HDF solution as data frames, without building the dictionary,
- :func:`save_solution_hdf` and :func:`save_plans_hdf` write the dictionary (the list of plans) to an HDF file.
"""
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import h5py
import numpy as np
import pandas as pd

from darpinstances.inout import load_json

HDF_EXTENSIONS = {".h5", ".hdf5", ".hdf"}

#: version written by this package. Version 2 added the action types ``wait`` and ``reroute`` and the attributes
#: ``total_waiting_time`` and ``total_service_time``; a file of version 1 is read the same way.
FORMAT_VERSION = 2

READABLE_FORMAT_VERSIONS = (1, 2)

#: value of the ``vehicle_index`` column of a plan assigned to the virtual vehicle
VIRTUAL_VEHICLE_INDEX = -1

ACTION_TYPES = {"pickup": 0, "drop_off": 1, "depot": 2, "wait": 3, "reroute": 4}

#: actions that have only an id, a type and a position; the other columns of their rows are zero
_MOVEMENT_ACTION_TYPES = {"wait", "reroute"}
_ACTION_TYPE_NAMES = {value: name for name, value in ACTION_TYPES.items()}

_COST_COMPONENT_PREFIX = "cost_component_"

_FLEET_SIZING_PROBLEM = "fleet-sizing"

#: rows per chunk of a compressed table
_MAX_CHUNK_ROWS = 65536

_PLAN_FIELDS = [
    ("cost", "<f8"),
    ("vehicle_index", "<i4"),
    ("departure_time", "<u4"),
    ("arrival_time", "<u4"),
    ("action_count", "<u4"),
]

_ACTION_DTYPE = np.dtype([
    ("arrival_time", "<u4"),
    ("departure_time", "<i4"),
    ("id", "<u4"),
    ("request_index", "<i4"),
    ("type", h5py.enum_dtype(ACTION_TYPES, basetype="i1")),
    ("position", "<u4"),
    ("min_time", "<u4"),
    ("max_time", "<u4"),
    ("service_duration", "<u2"),
])

_VEHICLE_DTYPE = np.dtype([("index", "<u4"), ("capacity", "<u4"), ("initial_location", "<i8")])

_DROPPED_REQUEST_DTYPE = np.dtype([
    ("index", "<u4"),
    ("min_travel_time", "<u4"),
    ("pickup_id", "<u4"),
    ("pickup_position", "<u4"),
    ("pickup_min_time", "<u4"),
    ("pickup_max_time", "<u4"),
    ("pickup_service_duration", "<u2"),
    ("drop_off_id", "<u4"),
    ("drop_off_position", "<u4"),
    ("drop_off_min_time", "<u4"),
    ("drop_off_max_time", "<u4"),
    ("drop_off_service_duration", "<u2"),
])

_SOLUTION_UINT_ATTRIBUTES = [
    "cost_minutes", "total_passenger_delay", "total_passenger_ride_time", "total_driving_time", "plan_count"
]

#: attributes added in the format version 2, kept optional so that older solutions can still be converted
_OPTIONAL_SOLUTION_UINT_ATTRIBUTES = ["total_waiting_time", "total_service_time"]


def is_hdf_path(path: Union[str, Path]) -> bool:
    """Whether the file is an HDF file according to its extension (``.h5``, ``.hdf5``, ``.hdf``)."""
    return Path(path).suffix in HDF_EXTENSIONS


def load_solution_data(filepath: Union[str, Path]) -> Dict:
    """
    Loads a solution file as the dictionary of the JSON solution format. The file format is given by the extension:
    HDF for the HDF extensions (see :func:`is_hdf_path`), JSON otherwise.
    """
    if is_hdf_path(filepath):
        return load_solution_hdf(filepath)
    return load_json(filepath)


def load_plans_data(filepath: Union[str, Path]) -> List[Dict]:
    """Loads a list of plans (e.g. the trips of the pooling) of either format as a list of plan dictionaries."""
    if is_hdf_path(filepath):
        return load_plans_hdf(filepath)
    return load_json(filepath)


# ---------------------------------------------------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------------------------------------------------

def _open(filepath: Union[str, Path]) -> h5py.File:
    logging.info("Loading HDF file from: %s", os.path.realpath(filepath))
    file = h5py.File(filepath, "r")
    version = int(file.attrs["format_version"])
    if version not in READABLE_FORMAT_VERSIONS:
        file.close()
        raise ValueError(
            f"HDF file {filepath} has the format version {version}, this package reads the versions "
            f"{', '.join(map(str, READABLE_FORMAT_VERSIONS))}"
        )
    return file


def _cost_components(names: List[str], values) -> Dict[str, float]:
    return {name[len(_COST_COMPONENT_PREFIX):]: float(value) for name, value in zip(names, values)}


def _position(node_index: int) -> Dict[str, int]:
    return {"index": node_index}


def _action(action_id, request_index, action_type, position, min_time, max_time, service_duration) -> Dict:
    action = {"id": action_id}
    if request_index >= 0:
        action["request_index"] = request_index
    action["type"] = action_type
    action["position"] = _position(position)
    if action_type in _MOVEMENT_ACTION_TYPES:
        return action
    action["min_time"] = min_time
    action["max_time"] = max_time
    action["service_duration"] = service_duration
    return action


def _vehicle(index: int, capacity: int, initial_location: int) -> Dict:
    return {
        "index": index,
        "capacity": capacity,
        "initial_location": initial_location if initial_location >= 0 else None,
    }


def _read_virtual_vehicle(group: h5py.Group) -> Optional[Dict]:
    if "virtual_vehicle" not in group:
        return None
    attributes = group["virtual_vehicle"].attrs
    return {
        "type": "virtual",
        "capacity": int(attributes["capacity"]),
        "time_to_start": int(attributes["time_to_start"]),
        "vehicle_count": int(attributes["vehicle_count"]),
    }


def _read_plan_set(group: h5py.Group) -> Tuple[List[Dict], List[Dict], Optional[Dict]]:
    """
    Reads the plan, action and vehicle tables.

    :return: the plans, the vehicles and the virtual vehicle (None when there is none), all as in the JSON format
    """
    plan_table = group["plans"][...]
    action_table = group["actions"][...]
    vehicles = [_vehicle(*row) for row in group["vehicles"][...].tolist()]
    vehicle_map = {vehicle["index"]: vehicle for vehicle in vehicles}
    virtual_vehicle = _read_virtual_vehicle(group)

    component_names = [name for name in plan_table.dtype.names if name.startswith(_COST_COMPONENT_PREFIX)]
    plan_rows = plan_table[[name for name, _ in _PLAN_FIELDS]].tolist()
    component_rows = plan_table[component_names].tolist() if component_names else None
    action_rows = action_table.tolist()

    plans = []
    first_action = 0
    for plan_index, (cost, vehicle_index, departure_time, arrival_time, action_count) in enumerate(plan_rows):
        plan = {"cost": cost}
        if component_rows is not None:
            plan["cost_components"] = _cost_components(component_names, component_rows[plan_index])
        # a copy, as in the JSON format, where every plan has its own vehicle object
        plan["vehicle"] = dict(virtual_vehicle if vehicle_index == VIRTUAL_VEHICLE_INDEX else vehicle_map[vehicle_index])
        plan["departure_time"] = departure_time
        plan["arrival_time"] = arrival_time
        plan["actions"] = [
            {
                "arrival_time": arrival,
                "departure_time": departure,
                "action": _action(
                    action_id, request_index, _ACTION_TYPE_NAMES[action_type], position, min_time, max_time,
                    service_duration
                ),
            }
            for arrival, departure, action_id, request_index, action_type, position, min_time, max_time,
            service_duration in action_rows[first_action:first_action + action_count]
        ]
        first_action += action_count
        plans.append(plan)

    if first_action != len(action_rows):
        raise ValueError("The action counts of the plans do not match the size of the action table")
    return plans, vehicles, virtual_vehicle


def load_solution_hdf(filepath: Union[str, Path]) -> Dict:
    """Loads a solution in the HDF format as the dictionary of the JSON solution format."""
    with _open(filepath) as file:
        attributes = file.attrs
        if not bool(attributes["feasible"]):
            return {"feasible": False}

        plans, vehicles, virtual_vehicle = _read_plan_set(file)

        solution: Dict[str, Any] = {"feasible": True, "cost": float(attributes["cost"])}
        component_names = [name for name in attributes if name.startswith(_COST_COMPONENT_PREFIX)]
        if component_names:
            components = _cost_components(component_names, [attributes[name] for name in component_names])
            # the order of the plans, as the attributes of an HDF object are not ordered
            if plans and "cost_components" in plans[0]:
                components = {name: components[name] for name in plans[0]["cost_components"]}
            solution["cost_components"] = components
        solution["cost_minutes"] = int(attributes["cost_minutes"])
        if "problem" in attributes:
            solution["problem"] = str(attributes["problem"])
            solution["vehicles"] = vehicles
        if virtual_vehicle is not None:
            solution["virtual_vehicle"] = virtual_vehicle
        for name in _SOLUTION_UINT_ATTRIBUTES[1:]:
            solution[name] = int(attributes[name])
        for name in _OPTIONAL_SOLUTION_UINT_ATTRIBUTES:
            if name in attributes:
                solution[name] = int(attributes[name])
        solution["plans"] = plans

        solution["dropped_requests"] = [
            {
                "index": index,
                "pickup": _action(
                    pickup_id, index, "pickup", pickup_position, pickup_min_time, pickup_max_time,
                    pickup_service_duration
                ),
                "drop_off": _action(
                    drop_off_id, index, "drop_off", drop_off_position, drop_off_min_time, drop_off_max_time,
                    drop_off_service_duration
                ),
                "min_travel_time": min_travel_time,
            }
            for index, min_travel_time, pickup_id, pickup_position, pickup_min_time, pickup_max_time,
            pickup_service_duration, drop_off_id, drop_off_position, drop_off_min_time, drop_off_max_time,
            drop_off_service_duration in file["dropped_requests"][...].tolist()
        ]
        return solution


def load_plans_hdf(filepath: Union[str, Path]) -> List[Dict]:
    """Loads a list of plans in the HDF format as a list of the plan dictionaries of the JSON format."""
    with _open(filepath) as file:
        return _read_plan_set(file)[0]


def load_solution_tables(filepath: Union[str, Path]) -> Tuple[Dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """
    Loads the tables of an HDF solution or plan list without building the dictionary of the JSON format; meant for
    the analysis of large solutions.

    :return: the attributes of the file, the plan table and the action table. The action table has the additional
        column ``plan`` with the index of the plan of the action, and its ``type`` column is categorical.
    """
    with _open(filepath) as file:
        attributes = {
            name: value.item() if isinstance(value, np.generic) else value for name, value in file.attrs.items()
        }
        if "feasible" in attributes and not attributes["feasible"]:
            return attributes, pd.DataFrame(), pd.DataFrame()
        plans = pd.DataFrame.from_records(file["plans"][...])
        actions = pd.DataFrame.from_records(file["actions"][...])

    actions["type"] = pd.Categorical.from_codes(actions["type"], categories=list(ACTION_TYPES))
    actions.insert(0, "plan", np.repeat(np.arange(len(plans)), plans["action_count"].to_numpy()))
    return attributes, plans, actions


# ---------------------------------------------------------------------------------------------------------------------
# writing
# ---------------------------------------------------------------------------------------------------------------------

def _write_table(group: h5py.Group, name: str, rows: List[tuple], dtype: np.dtype):
    table = np.array(rows, dtype=dtype)
    if len(table) == 0:
        # an empty dataset cannot be chunked
        group.create_dataset(name, data=table)
    else:
        group.create_dataset(
            name,
            data=table,
            chunks=(min(len(table), _MAX_CHUNK_ROWS),),
            shuffle=True,
            compression="gzip",
            compression_opts=4,
        )


def _node_index(position) -> int:
    """Node index of a position of the JSON format: an object with the index, or the index itself."""
    if isinstance(position, dict) and "index" in position:
        return position["index"]
    if isinstance(position, int):
        return position
    raise ValueError(
        f"The HDF format stores positions as node indices, the position {position!r} has none; use the JSON format"
    )


def _is_virtual(vehicle: Dict) -> bool:
    return vehicle.get("type") == "virtual"


def _vehicle_row(vehicle: Dict) -> tuple:
    initial_location = vehicle["initial_location"]
    return vehicle["index"], vehicle["capacity"], -1 if initial_location is None else _node_index(initial_location)


def _action_row(arrival_time, departure_time, action: Dict) -> tuple:
    return (
        arrival_time,
        departure_time,
        action["id"],
        action.get("request_index", -1),
        ACTION_TYPES[action["type"]],
        _node_index(action["position"]),
        # an action without a request has no time window and no service
        action.get("min_time", 0),
        action.get("max_time", 0),
        action.get("service_duration", 0),
    )


def _write_plan_set(
    group: h5py.Group, plans: List[Dict], vehicles: Optional[List[Dict]], virtual_vehicle: Optional[Dict]
):
    """
    Writes the plan, action and vehicle tables.

    :param vehicles: the vehicle list of the solution; None = the vehicles of the plans
    :param virtual_vehicle: the virtual vehicle of the solution; None = the virtual vehicle of the plans, if any
    """
    component_names = list(plans[0].get("cost_components", {})) if plans else []
    plan_dtype = np.dtype(_PLAN_FIELDS + [(_COST_COMPONENT_PREFIX + name, "<f8") for name in component_names])

    plan_rows = []
    action_rows = []
    plan_vehicles = {}
    for plan in plans:
        components = plan.get("cost_components", {})
        if list(components) != component_names:
            raise ValueError("HDF export: the plans do not have the same cost components")

        vehicle = plan["vehicle"]
        if _is_virtual(vehicle):
            vehicle_index = VIRTUAL_VEHICLE_INDEX
            if virtual_vehicle is None:
                virtual_vehicle = vehicle
        else:
            vehicle_index = vehicle["index"]
            plan_vehicles.setdefault(vehicle_index, vehicle)

        actions = plan["actions"]
        plan_rows.append(
            (plan["cost"], vehicle_index, plan["departure_time"], plan["arrival_time"], len(actions))
            + tuple(components.values())
        )
        for action_data in actions:
            action_rows.append(
                _action_row(action_data["arrival_time"], action_data["departure_time"], action_data["action"])
            )

    _write_table(group, "plans", plan_rows, plan_dtype)
    _write_table(group, "actions", action_rows, _ACTION_DTYPE)
    if vehicles is None:
        vehicles = list(plan_vehicles.values())
    _write_table(group, "vehicles", [_vehicle_row(vehicle) for vehicle in vehicles], _VEHICLE_DTYPE)

    if virtual_vehicle is not None:
        virtual_vehicle_group = group.create_group("virtual_vehicle")
        for name in ("capacity", "time_to_start", "vehicle_count"):
            virtual_vehicle_group.attrs[name] = np.uint64(virtual_vehicle[name])


def _create(filepath: Union[str, Path]) -> h5py.File:
    logging.info("Writing HDF file to: %s", os.path.realpath(filepath))
    file = h5py.File(filepath, "w")
    file.attrs["format_version"] = np.uint64(FORMAT_VERSION)
    return file


def save_solution_hdf(solution: Dict, filepath: Union[str, Path]):
    """
    Writes a solution given as the dictionary of the JSON solution format to an HDF file.
    Of an infeasible solution, only the ``feasible`` attribute is written.
    """
    with _create(filepath) as file:
        feasible = solution.get("feasible", True)
        file.attrs["feasible"] = np.bool_(feasible)
        if not feasible:
            return

        file.attrs["cost"] = np.float64(solution["cost"])
        for name, value in solution.get("cost_components", {}).items():
            file.attrs[_COST_COMPONENT_PREFIX + name] = np.float64(value)
        if "problem" in solution:
            file.attrs["problem"] = solution["problem"]
        for name in _SOLUTION_UINT_ATTRIBUTES:
            file.attrs[name] = np.uint64(solution[name])
        for name in _OPTIONAL_SOLUTION_UINT_ATTRIBUTES:
            if name in solution:
                file.attrs[name] = np.uint64(solution[name])

        _write_plan_set(file, solution["plans"], solution.get("vehicles"), solution.get("virtual_vehicle"))

        dropped_request_rows = []
        for request in solution["dropped_requests"]:
            pickup = request["pickup"]
            drop_off = request["drop_off"]
            dropped_request_rows.append((
                request["index"],
                request["min_travel_time"],
                pickup["id"],
                _node_index(pickup["position"]),
                pickup["min_time"],
                pickup["max_time"],
                pickup["service_duration"],
                drop_off["id"],
                _node_index(drop_off["position"]),
                drop_off["min_time"],
                drop_off["max_time"],
                drop_off["service_duration"],
            ))
        _write_table(file, "dropped_requests", dropped_request_rows, _DROPPED_REQUEST_DTYPE)


def save_plans_hdf(plans: List[Dict], filepath: Union[str, Path]):
    """Writes a list of the plan dictionaries of the JSON format (e.g. the trips of the pooling) to an HDF file."""
    with _create(filepath) as file:
        _write_plan_set(file, plans, None, None)
