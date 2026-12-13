# from __future__ import annotations
import logging
import math
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, time, timezone
from pathlib import Path
from typing import Iterable, Dict, List, Optional, Sequence, TextIO, Tuple, Union

import geojson
import pandas as pd
import yaml
from pyproj import Transformer
from scipy.spatial import KDTree
from tqdm.autonotebook import tqdm

import darpinstances.log
from darpinstances.inout import check_file_exists
# CostWeights is defined in cost_model and re-exported here for backward compatibility
from darpinstances.cost_model import CostWeights  # noqa: F401
from darpinstances.instance_objects import SLOT_TYPES, Coordinate, Passengers, Request, RequestConstraints, Vehicle
from darpinstances.utils import TimeLoader, DarpinstancesTimestampLoader
from darpinstances.travel_time_provider import (
    TravelTimeProvider,
    EuclideanTravelTimeProvider,
    MatrixTravelTimeProvider,
    GridTravelTimeProvider,
)
from roadgraphtool.distance_matrix_generator import resolve_dm_filepath


@dataclass
class OnlineMode:
    """
    The ``online_mode`` section of the instance config. In the online mode, a request is known from its time on and
    the solver re-plans in batches of ``batch_period`` seconds: the batch at time T plans the requests announced by T
    from the vehicle states at T and changes only what happens after T. Unless ``allow_delay_promised_pickup`` is set,
    the pickup time a batch schedules for a request is promised: a later batch may serve the request earlier, never
    later. Solvers must support the online mode explicitly.
    """
    on: bool = False
    batch_period: int = 0
    allow_delay_promised_pickup: bool = False


ONLINE_MODE_KEYS = ('on', 'batch_period', 'allow_delay_promised_pickup')


def load_online_mode(instance_config: dict) -> OnlineMode:
    """Parse the ``online_mode`` section; all off when absent. Unknown keys and a missing batch period are errors."""
    section = instance_config.get('online_mode')
    if section is None:
        return OnlineMode()
    if not isinstance(section, dict):
        raise ValueError(f"online_mode must be a mapping with the keys {ONLINE_MODE_KEYS}, got {section!r}")
    # YAML 1.1 parsers (PyYAML) read the bare key `on` as the boolean True
    section = {('on' if key is True else key): value for key, value in section.items()}
    unknown = set(section) - set(ONLINE_MODE_KEYS)
    if unknown:
        raise ValueError(f"unknown keys in online_mode: {sorted(unknown)}, supported keys: {ONLINE_MODE_KEYS}")
    online_mode = OnlineMode(
        on=bool(section.get('on', False)),
        batch_period=int(section.get('batch_period', 0)),
        allow_delay_promised_pickup=bool(section.get('allow_delay_promised_pickup', False)),
    )
    if online_mode.on and online_mode.batch_period <= 0:
        raise ValueError("online_mode.batch_period (seconds, greater than 0) is required when online_mode.on is true")
    return online_mode


class DARPInstanceConfiguration:
    def __init__(
        self,
        max_route_duration: int,
        max_ride_time: int,
        return_to_depot: bool = True,
        virtual_vehicles: bool = False,
        start_time: datetime = datetime.fromtimestamp(0, tz=timezone.utc),
        min_pause_length: int = 0,
        max_pause_interval: int = 0,
        travel_time_divider: int = 1,
        max_pickup_delay: int = 0,
        enable_negative_delay: bool = False,
        vehicle_capacity: Optional[int] = None,
        vehicle_capital_cost: Optional[float] = None,
        relative_delay_cost: float = 0,
        problem: str = "DARP",
        max_walking_distance: Optional[float] = None,
        cost_weights: Optional[CostWeights] = None,
        request_revenue: float = 0,
        min_plan_revenue: float = 0,
        online_mode: Optional[OnlineMode] = None,
    ):
        self.max_route_duration = max_route_duration
        self.max_ride_time = max_ride_time
        self.return_to_depot = return_to_depot
        self.virtual_vehicles = virtual_vehicles
        self.start_time = start_time
        self.min_pause_length = min_pause_length
        self.max_pause_interval = max_pause_interval
        self.travel_time_divider = travel_time_divider
        self.max_pickup_delay = max_pickup_delay
        self.enable_negative_delay = enable_negative_delay
        self.vehicle_capacity = vehicle_capacity
        self.vehicle_capital_cost = vehicle_capital_cost
        self.relative_delay_cost = relative_delay_cost
        self.problem = problem
        self.max_walking_distance = max_walking_distance
        # revenue per served request and the minimum revenue of a non-empty plan, in the unit of the cost
        self.request_revenue = request_revenue
        self.min_plan_revenue = min_plan_revenue
        # the online mode of the instance (see OnlineMode); off by default
        self.online_mode = online_mode if online_mode is not None else OnlineMode()
        if cost_weights is None:
            # legacy cost model expressed in the generalized weights
            cost_weights = CostWeights(
                passenger_delay_weight=relative_delay_cost,
                vehicle_capital_cost=vehicle_capital_cost if vehicle_capital_cost else 0.0,
            )
        self.cost_weights = cost_weights

    @property
    def is_fleet_sizing(self) -> bool:
        return self.problem.lower() == "fleet-sizing"


class DARPInstance:

    def __init__(
        self,
        requests: Iterable[Request],
        vehicles: Sequence[Vehicle],
        travel_time_provider: TravelTimeProvider,
        darp_instance_config: DARPInstanceConfiguration,
        distance_provider: Optional[MatrixTravelTimeProvider] = None,
    ):
        self.requests = requests
        self.vehicles: Sequence[Vehicle] = vehicles
        self.travel_time_provider = travel_time_provider
        self.darp_instance_config = darp_instance_config
        # optional node-to-node distance matrix in metres, needed only when the
        # cost model has a non-zero distance weight
        self.distance_provider = distance_provider
        self.request_map = {r.index: r for r in requests}


class Reader(ABC):

    @abstractmethod
    def read(self, filepath: str) -> DARPInstance:
        pass


def _set_config_defaults(config: Dict, defaults: Dict):
    for key, val in defaults.items():
        if isinstance(val, dict):
            _set_config_defaults(config[key], defaults[key])
        else:
            if key not in config:
                config[key] = defaults[key]


def load_instance_config(config_file_path: Path, set_defaults: bool = True) -> dict:
    config_file_path_abs = config_file_path.absolute()
    logging.info(f"Loading instance config from {config_file_path_abs}")
    with open(config_file_path_abs, 'r') as config_file:
        config = yaml.load(config_file, Loader=DarpinstancesTimestampLoader)
        config['config_dir'] = config_file_path_abs.parent

        if set_defaults:
            defaults = {
                'instance_dir': os.path.dirname(config_file_path),
                'map': {'path': config_file_path.parent / 'map'},
                'demand': {'type': 'generate', 'min_time': 0, 'max_time': 86_400  # 24:00
                },
                'vehicles': {'start_time': config['demand']['min_time']}}

            _set_config_defaults(config, defaults)
        return config


def resolve_instance_dm_filepath(instance_config: Dict) -> Path:
    """
    Resolve the distance matrix path of an instance config. Relative paths are
    resolved from the config directory (``config_dir``, set by
    load_instance_config), or from the current working directory when the
    config was built in code:

    - ``dm_filepath``, when set,
    - otherwise ``<area_dir>/dm.h5``, falling back to ``<area_dir>/dm.csv``
      (the shared area matrix, the same rule as the C++ instance reader),
    - otherwise the Road Graph Tool rules (``<export.dir>/dm.{csv,h5}``) for
      configs produced by the generation pipeline.
    """
    if 'dm_filepath' not in instance_config and 'area_dir' in instance_config:
        area_dir = Path(instance_config['area_dir'])
        if not area_dir.is_absolute():
            area_dir = Path(instance_config.get('config_dir', '.')) / area_dir
        dm_filepath = area_dir / 'dm.h5'
        if not dm_filepath.exists():
            dm_filepath = area_dir / 'dm.csv'
        return dm_filepath
    return Path(resolve_dm_filepath(instance_config))


def instance_problem_from_config(instance_config: Dict) -> str:
    raw = instance_config.get("problem", "DARP")
    if raw is None:
        return "DARP"
    s = str(raw).strip()
    return s if s else "DARP"


def instance_config_indicates_fleet_sizing(instance_config: Dict) -> bool:
    return instance_problem_from_config(instance_config).lower() == "fleet-sizing"


def load_vehicles_csv(vehicles_path: Path) -> List[Vehicle]:
    veh_data = darpinstances.inout.load_csv(vehicles_path, "\t")
    vehicles = []
    for index, veh in enumerate(veh_data):
        # legacy tab-separated form: position, capacity (all-standard seating)
        vehicles.append(Vehicle(index, int(veh[0]), [{"standard": int(veh[1])}]))

    return vehicles


# translation of the legacy slot-type spellings (Slot_Type request column,
# vehicle "slots"/"configurations" entries) to the unified vocabulary
_LEGACY_SLOT_TYPES = {
    "STANDARD_SEAT": "standard",
    "WHEELCHAIR": "wheelchair",
    "ELECTRIC_WHEELCHAIR": "electric_wheelchair",
    "SPECIAL_NEEDS_STROLLER": "stroller",
}


def _slot_type(name: str) -> str:
    """Map a slot-type name (unified or legacy spelling) to the unified vocabulary."""
    key = str(name).strip()
    if key in SLOT_TYPES:
        return key
    if key in _LEGACY_SLOT_TYPES:
        return _LEGACY_SLOT_TYPES[key]
    raise ValueError(f"Unknown slot type '{name}' (expected one of {SLOT_TYPES})")


def _passengers_from_slot_type(slot_type_name: Optional[str]) -> Passengers:
    """
    Translate a legacy per-request Slot_Type into the unified Passengers model:
    one traveller occupying one slot of the given type (NONE/absent means a
    standard passenger).
    """
    if slot_type_name is None or str(slot_type_name).strip() in ("", "NONE", "0"):
        return Passengers()
    slot = _slot_type(slot_type_name)
    if slot == "standard":
        return Passengers()
    return Passengers(standard=0, **{slot: 1})


def _load_datetime(string: str):
    return datetime.strptime(string, '%Y-%m-%d %H:%M:%S')


def _load_operation_time(value) -> datetime:
    """
    Load a vehicle operation window bound. Accepts either an integer (seconds,
    interpreted as a timestamp like the request times) or a datetime string.
    Always returns a timezone-aware datetime (UTC) so comparisons against the
    request times loaded by TimeLoader never mix naive and aware datetimes.
    """
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(int(value), tz=timezone.utc)
    parsed = _load_datetime(value)
    return parsed.replace(tzinfo=timezone.utc)


def _load_vehicle_configurations(veh: dict, index: int) -> List[Dict[str, int]]:
    """
    Load a vehicle's seating configurations as slot-type -> count dicts.
    Accepted forms:
    - "configurations": [{"standard": 4}, {"standard": 2, "wheelchair": 1}]
      (list of named-count dicts over SLOT_TYPES),
    - "capacity": N — sugar for a single all-standard configuration,
    - legacy "slots": [{"type": "WHEELCHAIR", "count": 1}, ...] — one
      configuration, translated to the unified vocabulary,
    - legacy "configurations": [{"STANDARD_SEAT": 2, "WHEELCHAIR": 1}, ...]
      (dicts keyed by the legacy enum spellings), translated likewise.
    """
    if "wheelchair_slots" in veh:
        raise ValueError(
            f"Vehicle {index}: 'wheelchair_slots' has been replaced by seating "
            "configurations — use \"configurations\": [{\"standard\": S, \"wheelchair\": W}]"
        )

    if "configurations" in veh:
        if "capacity" in veh:
            raise ValueError(f"Vehicle {index}: give either 'configurations' or 'capacity', not both")
        configurations = []
        for item in veh["configurations"]:
            if not isinstance(item, dict):
                raise ValueError(
                    f"Vehicle {index}: each configuration must be a slot-type -> count mapping, got {item!r}"
                )
            configuration = {}
            for name, count in item.items():
                slot = _slot_type(name)
                configuration[slot] = configuration.get(slot, 0) + int(count)
            configurations.append(configuration)
        if not configurations:
            raise ValueError(f"Vehicle {index}: 'configurations' must not be empty")
        return configurations

    if "slots" in veh:
        configuration = {}
        for item in veh["slots"]:
            slot = _slot_type(item["type"])
            configuration[slot] = configuration.get(slot, 0) + int(item["count"])
        return [configuration]

    if "capacity" in veh:
        return [{"standard": int(veh["capacity"])}]

    raise ValueError(f"Vehicle {index}: no seating given — provide 'configurations' or 'capacity'")


def load_vehicles_from_json(vehicles_path: Path, stations_path: Optional[Path] = None) -> List[Vehicle]:
    veh_data = darpinstances.inout.load_json(vehicles_path)
    stations = []
    if stations_path is not None and check_file_exists(stations_path, raise_ex=False):
        station_data = darpinstances.inout.load_csv(stations_path, "\t")
        for index, station in enumerate(station_data):
            stations.append(int(station[0]))
    vehicles = []
    for index, veh in enumerate(veh_data):
        configurations = _load_vehicle_configurations(veh, index)
        operation_start = _load_operation_time(veh["operation_start"]) if "operation_start" in veh else None
        operation_end = _load_operation_time(veh["operation_end"]) if "operation_end" in veh else None

        # position can be given directly as a node index, or via a station index
        # into station_positions.csv (legacy)
        if "position" in veh:
            initial_position = int(veh["position"])
        else:
            initial_position = stations[int(veh["station_index"])]

        vehicles.append(
            Vehicle(
                int(veh["id"]) if "id" in veh else index,
                initial_position,
                configurations,
                operation_start,
                operation_end,
                child_seats=int(veh.get("child_seats", 0)),
                equipment=set(veh.get("equipment", [])),
                max_drive_time=veh.get("max_drive_time"),
                max_drive_time_without_pause=veh.get("max_drive_time_without_pause"),
                min_pause=veh.get("min_pause"),
                return_to_depot=veh.get("return_to_depot"),
                cost_return_to_depot=bool(veh.get("cost_return_to_depot", False)),
            )
        )

    return vehicles


def load_vehicles(instance_dir_path: Path, instance_config: Dict) -> List[Vehicle]:
    # one option is to not define vehicles at all and let the system generate them at the pickup loactions
    if ('vehicles' in instance_config and 'origin' in instance_config['vehicles'] and instance_config['vehicles'][
        'origin'] == 'on-demand'):
        return []

    vehicles_path_csv = instance_dir_path / 'vehicles.csv'
    vehicles_path_json = instance_dir_path / 'vehicles.json'
    if 'vehicles' in instance_config and 'filepath' in instance_config['vehicles']:
        vehicles_path_json = instance_dir_path / instance_config['vehicles']['filepath']

    stations_path_csv = instance_dir_path / 'station_positions.csv'
    csv_exists = check_file_exists(vehicles_path_csv, raise_ex=False)
    json_exists = check_file_exists(vehicles_path_json, raise_ex=False)

    if json_exists:
        # station_positions.csv is only needed when vehicles reference stations
        # by index instead of carrying a position directly
        return load_vehicles_from_json(vehicles_path_json, stations_path_csv)
    elif csv_exists:
        return load_vehicles_csv(vehicles_path_csv)
    else:
        raise ValueError("Vehicles file .json or .csv was not found")


def _get_delay_config(instance_config: dict, canonical_key: str, alias_keys: Sequence[str] = ()) -> Optional[dict]:
    """
    Read a delay constraint config ({mode: absolute|relative, seconds|relative})
    by its canonical key, falling back to deprecated aliases.
    """
    for key in (canonical_key, *alias_keys):
        if key in instance_config:
            value = instance_config[key]
            if key != canonical_key:
                logging.warning("Config key '%s' is deprecated, use '%s' instead", key, canonical_key)
            return value
    return None


def _delay_seconds(delay_config: dict, min_travel_time: int | float) -> float:
    """
    Resolve a delay constraint config to seconds for one request. In relative
    mode, the configured factor multiplies the request's minimum travel time.
    """
    if delay_config['mode'] == 'absolute':
        return delay_config['seconds']
    return min_travel_time * delay_config['relative']


def _compute_max_delay(instance_config: dict, min_travel_time: int|float) -> float:
    # max_prolongation is the oldest alias: a plain absolute value
    if 'max_prolongation' in instance_config and 'max_delay' not in instance_config:
        return int(instance_config['max_prolongation'])
    delay_config = _get_delay_config(instance_config, 'max_delay', ('max_travel_time_delay',))
    return _delay_seconds(delay_config, min_travel_time)


def load_demand_legacy(
    demand_file: TextIO,
    instance_config: dict,
    travel_time_provider: TravelTimeProvider,
    demand_file_path: Path,
    time_loader: TimeLoader
):
    """
    Old loader for demand files in the format present in the original DARP instances requests.csv files. This loader
    should not be needed any more, as the new loader is more flexible, but it kept here for possible compatibility
    issues with old instances. It is used only for the old space-separated format files.

    @param demand_file: file object
    @param requests: list of requests to be filled
    @param instance_config: instance configuration
    @param travel_time_provider: travel time provider
    """
    action_id = 0
    index = 0
    travel_time_divider = instance_config.get('travel_time_divider', 1)

    if demand_file_path.suffix == '.di':
        column_indices = {'time': 1, 'origin': 2, 'destination': 3}
    else:
        # skip header
        demand_file.readline()
        column_indices = {'time': 0, 'origin': 1, 'destination': 2}
    time_column = column_indices['time']

    line_string = demand_file.readline()
    requests = []
    while line_string:
        line = line_string.split()
        request_id: int = int(index)

        request_datetime = time_loader.load_time_field(int(line[time_column]) / 1000)

        start_node = int(line[column_indices['origin']])
        end_node = int(line[column_indices['destination']])
        passengers = _passengers_from_slot_type(line[4] if len(line) > 4 else None)

        min_travel_time = travel_time_provider.get_travel_time(start_node, end_node)
        min_travel_time = min_travel_time / travel_time_divider

        max_prolongation = _compute_max_delay(instance_config, min_travel_time)
        max_pickup_delay = instance_config.get('max_pickup_delay', max_prolongation)

        max_pickup_time = request_datetime + timedelta(seconds=max_pickup_delay)
        # the drop-off window carries no extra pickup-delay slack: a late pickup
        # eats into the delay budget (unified max_delay semantics)
        max_drop_off_time = request_datetime + timedelta(seconds=int(min_travel_time)) + timedelta(
            seconds=max_prolongation
        )

        vehicle_id = int(line[5]) if len(line) > 5 else None
        requests.append(
            Request(
                request_id,
                action_id,
                start_node,
                request_datetime,
                max_pickup_time,
                action_id + 1,
                end_node,
                # min_drop_off_time,
                max_drop_off_time,
                math.ceil(min_travel_time),
                0,
                0,
                passengers=passengers,
                constraints=RequestConstraints(required_vehicle_id=vehicle_id),
            )
        )
        line_string = demand_file.readline()
        action_id += 2
        index += 1

    return requests


# sentinel: a per-request override column explicitly disables the constraint
_DISABLED = object()


def _parse_override(value):
    """
    Parse one cell of a per-request constraint override column:
    - empty / NaN -> None (inherit the config baseline),
    - -1 or 'off' -> disabled for this request,
    - any other number -> override value (0 is a legitimate limit).
    """
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip().lower()
        if stripped == '':
            return None
        if stripped == 'off':
            return _DISABLED
        value = float(stripped)
    if pd.isna(value):
        return None
    if value == -1:
        return _DISABLED
    return value


def _resolve_limit(override, baseline):
    """Merge one override with its baseline: inherit, disable, or replace."""
    if override is _DISABLED:
        return None
    if override is None:
        return baseline
    return override


def _optional_int(value) -> Optional[int]:
    if value is None or pd.isna(value):
        return None
    return int(value)


def _compute_min_pickup_time(instance_config: dict, desired_pickup_time: datetime) -> datetime:
    if 'enable_negative_delay' in instance_config and instance_config['enable_negative_delay']:
        min_time_including_negative_delay = desired_pickup_time - timedelta(seconds=instance_config['max_pickup_delay'])
        if 'min_time' in instance_config['demand']:
            instance_start_time = _load_datetime(instance_config['demand']['min_time'])
            if instance_start_time > min_time_including_negative_delay:
                return instance_start_time
        return min_time_including_negative_delay
    return desired_pickup_time


def get_nearest_node(kdtree: KDTree, transformer: Transformer, latitude: str, longitude: str) -> int:
    transformed_coords = transformer.transform(float(longitude), float(latitude))
    return int(kdtree.query([transformed_coords[0], transformed_coords[1]])[1])


# def _load_request(row: pd.DataFrame) -> Request:
#     return Request(
#         row['id'],
#         action_id,
#         start_node,
#         min_pickup_time,
#         max_pickup_time,
#         action_id + 1,
#         end_node,
#         max_drop_off_time,
#         math.ceil(min_travel_time),
#         0,
#         0,
#         equipment,
#         vehicle_id
#     )


def load_demand(demand_file: TextIO, instance_config: dict, travel_time_provider: TravelTimeProvider, time_loader: TimeLoader):
    """
    Function that loads requests from a csv file.

    @param demand_file: file object
    @param requests: list of requests to be filled
    @param instance_config: instance configuration
    @param travel_time_provider: travel time provider
    """

    # the presence of the SRID signals that the graph nodes for requests' origin and destination are not precomputed
    if 'srid' in instance_config:
        # Create a transformer object
        transformer = Transformer.from_crs("EPSG:4326", f"EPSG:{instance_config['srid']}", always_xy=True)

        # read the nodes
        input_stream = open(Path(instance_config['area_dir']) / 'maps/nodes.geojson', encoding='utf8')
        geojson_nodes = geojson.load(input_stream)
        coord_list = []
        for node in tqdm(geojson_nodes['features']):
            coords = node['geometry']['coordinates']

            # transform coordinates to UTM
            coords = transformer.transform(coords[0], coords[1])

            coord_list.append(coords)
        kdtree = KDTree(coord_list)

    travel_time_divider = instance_config.get('travel_time_divider', 1)

    request_data = pd.read_csv(demand_file)

    def _load_optional_time(value):
        """None for an empty cell, otherwise the parsed time field."""
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            return None
        return time_loader.load_time_field(value)

    # convert pickup time to datetime; the cell may be empty only for
    # pure-deadline (ALAP) requests — derived below, once travel times exist
    request_data['time'] = [_load_optional_time(time) for time in request_data['time']]

    # request submission time (dynamic DARP); optional column
    if 'request_time' in request_data.columns:
        request_data['request_time'] = [_load_optional_time(value) for value in request_data['request_time']]
    else:
        request_data['request_time'] = None

    # request id
    if not 'id' in request_data.columns:
        request_data['id'] = request_data.index

    # nodes
    if 'srid' in instance_config:
        request_data['start_node'] = [get_nearest_node(kdtree, transformer, lat, lon) for lat, lon in
            zip(request_data['Latitude_From'], request_data['Longitude_From'])]
        request_data['end_node'] = [get_nearest_node(kdtree, transformer, lat, lon) for lat, lon in
            zip(request_data['Latitude_To'], request_data['Longitude_To'])]
    else:
        request_data.rename(columns={'origin': 'start_node', 'destination': 'end_node'}, inplace=True)

    # minimum travel time from start to end node
    request_data['min_travel_time'] = [travel_time_provider.get_travel_time(start_node, end_node) / travel_time_divider
        for start_node, end_node in zip(request_data['start_node'], request_data['end_node'])]

    # service times per stop: the pickup_service_time / dropoff_service_time cell, otherwise the service_time cell
    # (both stops), otherwise the instance-wide service_time of the config, otherwise 0
    global_service_time = int(instance_config.get('service_time', 0))

    def _resolve_service_times(stop_column: str) -> pd.Series:
        resolved = pd.Series(global_service_time, index=request_data.index, dtype='float64')
        for column in ('service_time', stop_column):
            if column in request_data.columns:
                resolved = pd.to_numeric(request_data[column]).combine_first(resolved)
        return resolved.astype(int)

    request_data['pickup_service_time'] = _resolve_service_times('pickup_service_time')
    request_data['dropoff_service_time'] = _resolve_service_times('dropoff_service_time')

    # derive the desired pickup time for pure-deadline (ALAP) rows: 'time' may
    # be left empty only when required_arrival_time is set (README §Requests
    # Files) — earliest departure = max(request_time, required_arrival_time
    # − min travel time − pickup service time), with the request_time term
    # dropped when that column is absent
    if 'required_arrival_time' not in request_data.columns:
        request_data['required_arrival_time'] = None

    def _derive_desired_pickup(time_value, request_time, required_arrival_raw, service_time, min_travel_time):
        # pandas coerces None to NaT in datetime columns — treat both as absent
        if time_value is not None and not pd.isna(time_value):
            return time_value
        if required_arrival_raw is None or (not isinstance(required_arrival_raw, str) and pd.isna(required_arrival_raw)):
            raise ValueError(
                "request with an empty 'time' cell but no 'required_arrival_time' — "
                "'time' may be left empty only for pure-deadline (ALAP) requests"
            )
        deadline = time_loader.load_time_field(required_arrival_raw)
        derived = deadline - timedelta(seconds=round(min_travel_time) + int(service_time))
        if request_time is not None and not pd.isna(request_time) and request_time > derived:
            derived = request_time
        return derived

    request_data['time'] = [
        _derive_desired_pickup(*fields) for fields in zip(
            request_data['time'], request_data['request_time'], request_data['required_arrival_time'],
            request_data['pickup_service_time'], request_data['min_travel_time'])
    ]

    # min pickup time
    request_data['min_pickup_time'] = [_compute_min_pickup_time(instance_config, desired_pickup_time) for
        desired_pickup_time in request_data['time']]

    # required vehicle id, if not present, set to -1
    if 'required_vehicle_id' not in request_data:
        request_data['required_vehicle_id'] = None

    # action ids
    request_data['pickup_action_id'] = request_data.index * 2
    request_data['drop_off_action_id'] = request_data.index * 2 + 1

    def cell(row, name, default=None):
        """Read an optional column from a row."""
        value = getattr(row, name, None)
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            return default
        return value

    # config baselines for the per-request overridable constraints
    max_pickup_delay_config = instance_config.get('max_pickup_delay')
    max_ride_time_config = instance_config.get('max_ride_time')
    max_walking_distance_config = instance_config.get('max_walking_distance')
    max_travel_delay_config = _get_delay_config(instance_config, 'max_travel_delay')
    has_max_delay_config = (
        'max_delay' in instance_config
        or 'max_travel_time_delay' in instance_config
        or 'max_prolongation' in instance_config
    )

    requests = []
    for row in request_data.itertuples(index=False):
        min_travel_time = row.min_travel_time
        desired_pickup_time = row.time  # for ALAP rows: the derived earliest departure

        # max_delay: anchored to the requested pickup time, expressed as the
        # derived action max times (window-based)
        max_delay_override = _parse_override(cell(row, 'max_delay'))
        if max_delay_override is _DISABLED:
            max_delay = None
        elif max_delay_override is not None:
            # a numeric override is interpreted in the mode of the config baseline
            delay_config = _get_delay_config(instance_config, 'max_delay', ('max_travel_time_delay',))
            if delay_config is not None and delay_config.get('mode') == 'relative':
                max_delay = min_travel_time * max_delay_override
            else:
                max_delay = max_delay_override
        elif has_max_delay_config:
            max_delay = _compute_max_delay(instance_config, min_travel_time)
        else:
            max_delay = None

        # max_pickup_delay: bounds the pickup time; legacy fallback is max_delay
        pickup_delay_override = _parse_override(cell(row, 'max_pickup_delay'))
        pickup_delay_baseline = max_pickup_delay_config if max_pickup_delay_config is not None else max_delay
        max_pickup_delay = _resolve_limit(pickup_delay_override, pickup_delay_baseline)

        # derived action time windows; None = unbounded. The drop-off window is
        # the requested pickup time + minimal travel time + max_delay, with NO
        # extra pickup-delay slack: a late pickup eats into the delay budget
        # (the window is exactly `arrival - (request time + min travel time)
        # <= max_delay`, matching the allocator's max-delay predicate)
        max_pickup_time = (
            desired_pickup_time + timedelta(seconds=float(max_pickup_delay)) if max_pickup_delay is not None else None
        )
        if max_delay is None:
            max_drop_off_time = None
        else:
            max_drop_off_time = desired_pickup_time + timedelta(
                seconds=round(min_travel_time + max_delay)
            )

        # max_travel_delay: anchored to the actual pickup, checked during the
        # plan walk; resolved to seconds per request here
        travel_delay_override = _parse_override(cell(row, 'max_travel_delay'))
        if travel_delay_override is _DISABLED:
            max_travel_delay = None
        elif travel_delay_override is not None:
            if max_travel_delay_config is not None and max_travel_delay_config.get('mode') == 'relative':
                max_travel_delay = min_travel_time * travel_delay_override
            else:
                max_travel_delay = travel_delay_override
        elif max_travel_delay_config is not None:
            max_travel_delay = _delay_seconds(max_travel_delay_config, min_travel_time)
        else:
            max_travel_delay = None

        max_ride_time = _resolve_limit(_parse_override(cell(row, 'max_ride_time')), max_ride_time_config)
        if not max_ride_time:
            max_ride_time = None

        max_walking_distance = _resolve_limit(
            _parse_override(cell(row, 'max_walking_distance')), max_walking_distance_config
        )

        required_arrival_raw = cell(row, 'required_arrival_time')
        required_arrival_time = (
            time_loader.load_time_field(required_arrival_raw) if required_arrival_raw is not None else None
        )

        # max_earliness: the symmetric earliness bound before the required
        # arrival time. The column defaults to the request's max_travel_delay
        # (the historical behaviour); -1 makes the earliness unbounded while
        # keeping the arrival deadline itself in force.
        earliness_override = _parse_override(cell(row, 'max_earliness'))
        if earliness_override is _DISABLED:
            max_earliness = None
        elif earliness_override is not None:
            max_earliness = earliness_override
        else:
            max_earliness = max_travel_delay

        constraints = RequestConstraints(
            max_travel_delay=max_travel_delay,
            max_ride_time=int(max_ride_time) if max_ride_time is not None else None,
            max_walking_distance=max_walking_distance,
            required_arrival_time=required_arrival_time,
            resolved=True,
            max_earliness=max_earliness,
        )

        # travelling group: per-slot-type counts; a legacy Slot_Type column is
        # translated when no passengers_* column is given for the request
        slot_type_legacy = cell(row, 'Slot_Type')
        passenger_counts = {
            slot: _optional_int(cell(row, f'passengers_{slot}')) for slot in SLOT_TYPES
        }
        children_in_seat = _optional_int(cell(row, 'passengers_children_in_seat'))
        if all(count is None for count in passenger_counts.values()) and children_in_seat is None:
            passengers = _passengers_from_slot_type(slot_type_legacy)
        else:
            passengers = Passengers(
                standard=passenger_counts['standard'] if passenger_counts['standard'] is not None else 1,
                wheelchair=passenger_counts['wheelchair'] or 0,
                electric_wheelchair=passenger_counts['electric_wheelchair'] or 0,
                stroller=passenger_counts['stroller'] or 0,
                children_in_seat=children_in_seat or 0,
            )

        constraints.required_vehicle_id = _optional_int(row.required_vehicle_id)
        constraints.exclusive = bool(int(cell(row, 'exclusive', 0)))
        required_equipment_raw = cell(row, 'required_equipment', '')
        constraints.required_equipment = {
            token.strip() for token in str(required_equipment_raw).split(';') if token.strip()
        }

        requests.append(
            Request(
                row.id,
                row.pickup_action_id,
                row.start_node,
                row.min_pickup_time,
                max_pickup_time,
                row.drop_off_action_id,
                row.end_node,
                max_drop_off_time,
                math.ceil(min_travel_time),
                row.pickup_service_time,
                row.dropoff_service_time,
                passengers=passengers,
                constraints=constraints,
                walk_to_origin=float(cell(row, 'walk_to_origin_m', 0.0)),
                walk_from_destination=float(cell(row, 'walk_from_dest_m', 0.0)),
                # NaT (pandas' missing datetime) normalised to None
                request_time=None if pd.isna(row.request_time) else row.request_time,
            )
        )

    return requests


def _load_cost_weights(instance_config: dict) -> CostWeights:
    """
    Load the generalized cost model weights from the ``cost:`` section (see
    darpinstances.cost_model). The defaults reproduce the legacy cost exactly:
    travel time, plus drop-off delay weighted by demand.relative_delay_cost,
    plus vehicles.capital_cost per non-empty plan. Unknown keys are rejected.
    """
    return CostWeights.from_config(instance_config)


def load_instance(
    filepath: Path,
    travel_time_provider: MatrixTravelTimeProvider = None,
    demand_file_name: Optional[str] = None,
    fleet_sizing: bool = False,
) -> Tuple[DARPInstance, TimeLoader]:
    instance_config = load_instance_config(filepath, set_defaults=False)
    instance_dir_path = filepath.parent

    effective_fleet_sizing = fleet_sizing or instance_config_indicates_fleet_sizing(instance_config)

    # Here, we are completing the possibly relative paths. Therefore, we need to change the dir because dm path
    # loaded from instance config is relative to the instance dir
    os.chdir(instance_dir_path)
    if demand_file_name is None:
        demand_path = Path(instance_config['demand']['filepath'])
    else:
        demand_path = instance_dir_path / demand_file_name
    check_file_exists(demand_path)

    vehicles = (
        load_vehicles(instance_dir_path, instance_config) if not effective_fleet_sizing else []
    )

    # dm loading
    if travel_time_provider is None:
        if instance_config.get('type') == 'grid':
            size = instance_config['size']
            distance = instance_config['distance']
            travel_time_provider = GridTravelTimeProvider(size, distance)
            logging.info("Using grid travel time provider (size=%s, distance=%s)", size, distance)
        else:
            dm_filepath = resolve_instance_dm_filepath(instance_config)
            check_file_exists(dm_filepath)
            logging.info("Reading dm from: {}".format(os.path.realpath(dm_filepath)))
            travel_time_provider = MatrixTravelTimeProvider.read_from_file(dm_filepath)
    else:
        logging.info("Using provided travel time provider")

    cost_weights = _load_cost_weights(instance_config)

    # optional distance matrix in metres, needed only for distance-based cost;
    # integer metres quantized at the source (like dm.csv is integer seconds),
    # so the default integer dtype applies
    if cost_weights.distance_weight != 0 and 'dist_filepath' not in instance_config:
        raise ValueError(
            "The instance config sets cost.distance_weight to {} but has no dist_filepath "
            "(the distance matrix generated by Road Graph Tool, dm_generator.distance_matrix)".format(
                cost_weights.distance_weight))
    distance_provider = None
    if 'dist_filepath' in instance_config:
        dist_filepath = Path(instance_config['dist_filepath'])
        check_file_exists(dist_filepath)
        logging.info("Reading distance matrix from: {}".format(os.path.realpath(dist_filepath)))
        distance_provider = MatrixTravelTimeProvider.read_from_file(dist_filepath)

    logging.info("Reading DARP instance from: {}".format(os.path.realpath(demand_path)))

    with open(demand_path, "r", encoding="utf-8") as demand_file:
        file_begin = demand_file.tell()
        header = demand_file.readline()
        demand_file.seek(file_begin)
        time_loader = None
        if ',' in header:
            time_loader = TimeLoader()
            requests = load_demand(demand_file, instance_config, travel_time_provider, time_loader)
        else:
            instance_time = None
            if 'min_time' in instance_config['demand']:
                instance_time = _load_datetime(instance_config['demand']['min_time'])
            elif 'vehicles' in instance_config:
                if 'operation_start' in instance_config['vehicles']:
                    instance_time = _load_datetime(instance_config['vehicles']['operation_start'])
                elif 'start_time' in instance_config['vehicles']:
                    # a YAML timestamp is loaded as a datetime, a quoted one as a string
                    instance_time = instance_config['vehicles']['start_time']
                    if isinstance(instance_time, str):
                        instance_time = _load_datetime(instance_time)
            if instance_time is None:
                time_loader = TimeLoader()
            else:
                instance_date = datetime.combine(instance_time.date(), time(), tzinfo=timezone.utc)
                time_loader = TimeLoader(instance_date)
            requests = load_demand_legacy(demand_file, instance_config, travel_time_provider, demand_path, time_loader)

    max_pickup_delay = instance_config.get('max_pickup_delay', 0)
    enable_negative_delay = instance_config.get('enable_negative_delay', False)

    start_time = instance_config.get('start_time', datetime.fromtimestamp(0, tz=timezone.utc))
    min_pause_length = 0
    max_pause_interval = 0
    vehicle_capacity = None  # by default, each vehicle defines its own capacity
    vehicle_capital_cost = None
    if 'vehicles' in instance_config:
        min_pause_length = instance_config['vehicles'].get('min_pause_length', 0)
        max_pause_interval = instance_config['vehicles'].get('max_pause_interval', 0)

        if 'capacity' in instance_config['vehicles']:
            vehicle_capacity = instance_config['vehicles']['capacity']
        if 'capital_cost' in instance_config['vehicles']:
            vehicle_capital_cost = instance_config['vehicles']['capital_cost']

    travel_time_divider = instance_config.get('travel_time_divider', 1)
    relative_delay_cost = instance_config.get('demand', {}).get('relative_delay_cost', 0)
    problem = instance_problem_from_config(instance_config)

    # route/ride limits and the depot-return rule come from the instance config (in seconds);
    # they default to disabled to keep legacy instances unchanged
    max_route_duration = instance_config.get('max_route_duration', 0)
    max_ride_time = instance_config.get('max_ride_time', 0)
    return_to_depot = instance_config.get('return_to_depot', False)

    darp_instance_config = DARPInstanceConfiguration(
        max_route_duration,
        max_ride_time,
        return_to_depot,
        False,
        start_time,
        min_pause_length,
        max_pause_interval,
        travel_time_divider,
        max_pickup_delay,
        enable_negative_delay,
        vehicle_capacity,
        vehicle_capital_cost,
        relative_delay_cost,
        problem,
        max_walking_distance=instance_config.get('max_walking_distance'),
        cost_weights=cost_weights,
        request_revenue=instance_config.get('request_revenue', 0),
        min_plan_revenue=instance_config.get('min_plan_revenue', 0),
        online_mode=load_online_mode(instance_config),
    )

    darp_instance = DARPInstance(
        requests, vehicles, travel_time_provider, darp_instance_config, distance_provider
    )

    return darp_instance, time_loader
