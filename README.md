<picture>
  <source media="(prefers-color-scheme: dark)" srcset="figures/banner_dark.png">
  <source media="(prefers-color-scheme: light)" srcset="figures/banner_light.png">
  <img alt="Collage displaying different steps of the instance generation, the speed model, demand zones and generated request origins." src="figures/banner_light.png">
</picture>



# Large-scale Ridesharing DARP Instances Based on Real Travel Demand

[![arXiv link](http://img.shields.io/badge/Paper-arXiv%3A2305.18859-B31B1B.svg?style=flat)](https://arxiv.org/abs/2305.18859)
[![Dataset DOI](https://img.shields.io/static/v1?label=Dataset&message=DOI%3A10.5281/zenodo.7986103&color=1682D4)](https://doi.org/10.5281/zenodo.7986103)
![Licence badge](https://img.shields.io/github/license/aicenter/Ridesharing_DARP_instances)

This repository presents a set of large-scale ridesharing Dial-a-Ride Problem (DARP) instances. The instances were created as a standardized set of ridesharing DARP problems for the purpose of benchmarking and comparing different solution methods.  

The instances are based on real demand and realistic travel time data from 3 different US cities, Chicago, New York City and Washington, DC. The instances consist of real travel requests from the selected period, positions of vehicles with their capacities and realistic shortest travel times between all pairs of locations in each city.

The instances and results of two solution methods, the Insertion Heuristic and the optimal Vehicle-group Assignment method, can be found in the linked dataset.

The dataset and methodology used to create it are described in the paper [Large-scale Ridesharing DARP Instances Based on Real Travel Demand](https://arxiv.org/abs/2305.18859). This paper was accepted to the [Intelligent Transportation Systems Conference 2023](https://2023.ieee-itsc.org/) ([see the PowerPoint presentation](./presentation-final.pptx)).



## Table of contents

- [Instances and Results download](#instances-and-results-download)
- [Time Format](#time-format)
- [Instances](#instances)
  - [Instance configuration file](#instance-configuration-file)
  - [Requests Files](#requests-files)
  - [Vehicles Files](#vehicles-files)
  - [Distance Matrix - the travel time model](#distance-matrix-the-travel-time-model)
  - [Instance Interpretation and Usage](#instance-interpretation-and-usage)
  - [Instance metadata and supporting files](#instance-metadata-and-supporting-files)
  - [Online mode](#online-mode)
  - [Instance generation config files](#instance-generation-config-files)
  - [Visualization files](#visualization-files)
- [Results](#results)
  - [Solution file](#solution-file)
  - [Solution file in the HDF format](#solution-file-in-the-hdf-format)
  - [Solution meta-data](#solution-meta-data)
- [Instance Creation](#instance-creation)
  - [Sizing](#sizing)
  - [Public Datasets used in the creation of the instances](#public-datasets-used-in-the-creation-of-the-instances)
- [Graph Editor](#graph-editor)
- [Solution Checker](#solution-checker)
  - [Command line usage](#command-line-usage)
- [Citation](#citation)
- [License](#license)



## Instances and Results download

[![Dataset DOI](https://img.shields.io/static/v1?label=Dataset&message=DOI%3A10.5281/zenodo.7986103&color=1682D4)](https://doi.org/10.5281/zenodo.7986103)

The dataset of instances and associated results are available through the dataset repository Zenodo. The dataset is compressed by [7zip](https://7-zip.org/) to adhere to the Zenodo dataset size limits, with some of the archives split into multiple parts. The distance matrices, instances, and results are in separate archives. However, the folder structure inside the archives follows the schema described below. Thus, unpacking the distance matrix archives places them in an appropriate directory in the `Instances` folder.  The dataset is licensed under the [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/) license.


## Terminology
When solving the DARP problem, for each request, we need to determine two times:

- pickup time, and
- drop-off time.

In line with the DARP literature, these times represent the start of the service, i.e., the start of the on-boarding process, and the start of the off-boarding process, respectively.

For both pickup and drop-off, the pasanger may request a specific ideal time,  we call it the *desired pickup time*, and *desired drop-off time*.
Also, these times are often constrained by a *time window*, we call these constraints:

- *earliest pickup/drop-off time*
- *latest pickup/drop-off time*

With each action (pickup/drop-off) a *service duration* is associated. We may also refer to it as to:

- *boarding duration* for pickup,
- *unboarding duration* for drop-off.

(In the file formats, the JSON schemas call this field `service_duration`; the `requests.csv` columns keep the legacy name `service_time`: `pickup_service_time`, `dropoff_service_time`, and `service_time` for both stops.)


## Time Format
All times in both the instances and the results can be expressed in two formats:

- datetime string in the format `yyyy-mm-dd HH:MM:SS` (preferred format), and
- seconds (legacy format)

In case seconds are used, the datetime is calculated as *instance start time* + seconds.
The instance start time is configured in the [instance configuration file](#Instance-configuration-file). If not provided, the instance start time is set to the [Unix timestamp](https://en.wikipedia.org/wiki/Unix_time) 0 (1970-01-01 00:00:00).

## Instances
Each area has its own folder in the `📁Instances directory. This direcory contains the distance matrix (travel time model) and map files.
The instances are then organized into directories based on their parameters. 
That is, an instance in an *area*, with a given *_start time_*, *duration* and *max delay* $\Delta$ is in the following directory structure:

```text
📁 Instances/<area>/
├── 🗎 dm.hd5
└── 📁instances/start_<start time>/duration_<duration>/max_delay_<max delay>/
    ├── 🗎 vehicles.csv
    └── 🗎 requests.csv
    └── 🖺 config.yaml
```
and consists of three files, `vehicles.csv`, `requests.csv` and `config.yaml`.

Beyond the core fields, each file supports a set of **optional** fields (marked as such in the reference sections below); instances that omit them behave exactly as the core format describes. Together the optional fields form the unified format shared with real-time DRT allocators: per-request constraint overrides, slot-based seating configurations, named vehicle equipment, driver rules, and a generalized cost model.

### Instance configuration file

`📁 Instances/<area>/instances/start_<start time>/duration_<duration>/max_delay_<max delay>/config.yaml`

The instance configuration file has the following structure (**bold** fields are required, *italic* fields are used for the instance generation process and should be ignored when using the instances, and all remaining fields are optional — instances that omit them behave exactly as the core format describes):


- `area_dir`: path to the area directory. Only used for automatic construction of paths to files shared between instances in the same area
- *`area_id`*: id of the area used during the instance generation process
- `cost`: generalized cost weights, see [Generalized cost model](#generalized-cost-model-cost-config-section) below
- **`demand`**:
    - *`dataset`*: dataset id(s) used to generate the demand
    - **`filepath`**: path to the demand file. `./requests.csv` (or `./trips.di` legacy format)
    - *`max_time`*: the end time of the demand selection interval
    - *`min_time`*: the start time of the demand selection interval
    - *`mode`*: mode used for creating the demand. Can be 'load' for loading the demand from the file or 'generate' for generating the demand
    - *`positions_set`*: id of the set of positions used to generate the demand.
    - *`time_set`*: id of the set of times used to generate the demand.
- `dist_filepath`: path to a node-to-node distance matrix in metres (same format as `dm`), needed only for distance-based cost; a non-zero `cost.distance_weight` without it is an error. The matrix contains integer metres, quantized once at the source that generated it (mirroring the integer seconds of the travel time matrix), so all consumers see identical distances. [Road Graph Tool](https://github.com/aicenter/road-graph-tool) generates it next to the travel time matrix with `dm_generator.distance_matrix: true`: the lengths of the fastest paths of the travel time matrix (ties broken by the shorter path), rounded once per pair.
- `dm_filepath`: path to the distance matrix file, relative to the instance directory. If not provided, `<area_dir>/dm.h5` is used, falling back to `<area_dir>/dm.csv` if the HDF5 file does not exist
- *`map`*:
    - *`SRID`*: id of the spatial reference system used for spherical projection.
    - *`SRID_plane`*: id of the spatial reference system used for planar projection.
- `max_delay`: the requested-time-anchored delay budget (see [Instance Interpretation and Usage](#instance-interpretation-and-usage)); `max_travel_time_delay` and plain-seconds `max_prolongation` remain as deprecated aliases:
    - `mode`: mode of the delay calculation. Can be 'absolute' for the absolute delay or 'relative' for the delay relative to the minimal travel time
    - `relative`: proportion of the delay relative to the minimal travel time. 1.0 means the maximal delay is equal to the minimal travel time
    - `seconds`: absolute delay in seconds
- `max_pickup_delay`: maximum delay for the pickup in seconds.
- `max_ride_time`: maximum ride duration per request (seconds)
- `max_route_duration`: maximum plan duration per vehicle (seconds)
- `max_travel_delay`: the boarding-anchored delay budget (see [Instance Interpretation and Usage](#instance-interpretation-and-usage)); same `mode`/`seconds`/`relative` structure as `max_delay`
- `max_walking_distance`: maximum walking distance to origin / from destination (metres)
- `min_plan_revenue`: the minimum revenue of every non-empty plan: the requests a plan serves must earn at least this value in total (`request_revenue` each), in the unit of the [cost](#generalized-cost-model-cost-config-section). Default 0 (no minimum). **Solvers must support this constraint explicitly; a solver that does not support it must refuse an instance with a non-zero value.** The solution checker reports a violation as `MIN_PLAN_REVENUE`.
- `online_mode`: the online (dynamic) mode of the instance, see [Online mode](#online-mode). **Solvers must support the online mode explicitly; a solver that does not support it must refuse an instance with `on: true`.**
    - `on`: whether the instance is online. Default `false`. (YAML 1.1 parsers such as PyYAML read the bare key `on` as a boolean; the loaders accept that spelling, or quote the key: `"on": true`.)
    - `batch_period`: the length of a planning batch in seconds: the solver waits this long for new requests before re-planning. Required when `on` is `true`.
    - `allow_delay_promised_pickup`: whether a pickup time assigned (promised) to a request in one batch may be moved later by a later batch. Default `false`: a promised pickup may only be moved earlier.
- `problem`: Problem type. Default is Dial-a-Ride Problem (DARP). Can be 'DARP' or 'fleet-sizing'. In case of 'fleet-sizing' mode, vehicles are not supposed to be loaded as an input. Instead, they are supposed to be generated by the solver. A vehicle generated by the solver starts at its first pickup (the first leg takes no time and costs nothing), and its plan departs there; the vehicle capacity is `vehicles.capacity`, if given, and the plan duration is limited by `max_route_duration`.
- `request_revenue`: the revenue of a served request, in the unit of the cost; used by `min_plan_revenue`. Default 0.
- `return_to_depot`: vehicles must return to their initial position (bool)
- `vehicles`:
    - `capacity`: the capacity of every vehicle; in the fleet-sizing mode, the capacity of the vehicles generated by the solver.
    - `capital_cost`: the capital cost per vehicle.
    - `operation_start` or `start_time` (deprecated): the start time of the vehicle operation (unless specified in the vehicles file)
        - it is considered an error to provide `operation_start` in both the instance configuration file and the vehicles file
    - `vehicle_capacity`: the capacity of the vehicles.
    - *`vehicle_count`*: the number of vehicles in the vehicle file.
    
- *`save_shp`*: whether to save the shapefiles for the instance.
- `service_time`: the service time (seconds) of every pickup and drop-off whose request sets none, see the service time columns of the [Requests Files](#requests-files). Default 0.
- `start_time`: the start time of the instance. This time is used to calculate times that are specified in seconds. If not provided, the instance start time is set to the [Unix timestamp](https://en.wikipedia.org/wiki/Unix_time) 0 (1970-01-01 00:00:00).

The per-request constraints (`max_delay`, `max_travel_delay`, `max_pickup_delay`, `max_ride_time`, `max_walking_distance`) act as instance-wide baselines that individual requests can override, see [Requests Files](#requests-files).

#### Generalized cost model (`cost` config section)

```yaml
cost:
  travel_time_weight: 1.0     # per second of vehicle travel
  distance_weight: 0.0        # per metre of vehicle travel (requires dist_filepath)
  ride_time_weight: 0.0       # per passenger-second of riding
  passenger_delay_weight: 0.0 # per passenger-second of drop-off delay vs the ideal direct ride
  earliness_weight: 0.0       # per second of arrival before required_arrival_time
  plan_duration_weight: 0.0   # per second of plan duration
  fixed_plan_cost: 0.0        # per non-empty plan
  vehicle_capital_cost: 0.0   # per non-empty plan
  accounting: per_traveller   # or per_request, see below
```

The cost of a plan is the sum of the weighted components below; the cost of a solution is the sum of its plan costs. The defaults reproduce the legacy cost exactly: total travel time + `demand.relative_delay_cost` × drop-off delay + `vehicles.capital_cost` per non-empty plan (the two legacy fields remain as the defaults of the corresponding weights). Costs are real numbers (the solution checker tolerates a difference of 1 cost unit per plan and per solution). Keys under `cost` other than the ones below are rejected by the loader.

| Component | Config weight | Quantity [unit] | Default | Legacy fallback | Applies to |
|-----------|---------------|-----------------|---------|-----------------|------------|
| `travel_time` | `travel_time_weight` | vehicle travel time [s], including accepted late arrivals (`--allow-late-arrival`) and the priced depot return | 1.0 | | every leg |
| `distance` | `distance_weight` | vehicle travel distance [m], requires `dist_filepath` | 0.0 | | every leg |
| `ride_time` | `ride_time_weight` | ride from the pickup departure to the drop-off arrival [passenger-s] | 0.0 | | every drop-off (scaled by `accounting`) |
| `passenger_delay` | `passenger_delay_weight` | drop-off delay versus the ideal direct ride starting at the desired pickup time [passenger-s] | 0.0 | `demand.relative_delay_cost` | every drop-off (scaled by `accounting`) |
| `earliness` | `earliness_weight` | arrival before `required_arrival_time` [s] | 0.0 | | every drop-off |
| `plan_duration` | `plan_duration_weight` | plan departure to the end of the last action or the depot return [s] | 0.0 | | non-empty plans |
| `fixed_plan` | `fixed_plan_cost` | constant | 0.0 | | non-empty plans |
| `vehicle_capital` | `vehicle_capital_cost` | constant | 0.0 | `vehicles.capital_cost` | non-empty plans |

The components are defined once, in the registry `COST_COMPONENTS` of [`python/darpinstances/cost_model.py`](python/darpinstances/cost_model.py), which drives the config loading, the solution checker and the schema tests.

##### Per-component breakdown (`cost_components`)

Solution files may report, per plan and for the whole solution, the optional object `cost_components` mapping component keys (first column above) to their **weighted contributions**, which sum to `cost` (see [`JSON/cost_components.schema.json`](JSON/cost_components.schema.json)). Omitted components contribute 0. When present, the solution checker validates every reported component against its own computation (`PLAN_COST_COMPONENT`, `SOLUTION_COST_COMPONENT` failures).

##### Adding a cost component

1. Add a `CostComponent` entry to `COST_COMPONENTS` in `python/darpinstances/cost_model.py` (key, config weight key, unit, default, how it is measured, optional legacy fallback).
2. Accumulate its raw quantity in `SolutionChecker.check_plan` (`raw["<key>"] += ...`) in `python/darpinstances/solution_checker.py`; constants need no accumulation.
3. Add the key to `JSON/cost_components.schema.json` (the tests in `python/tests/test_cost_model.py` enforce that the schema and the registry agree).
4. Add a row to the table above and a `CHANGELOG.md` entry.
5. Solvers: implement the component in the C++ cost evaluator of DARP-Benchmark, or leave it in its list of unsupported weights so that the benchmark rejects instances with a non-zero weight.

`accounting` selects how the passenger components accumulate:

- `per_traveller` (default, legacy): ride time and drop-off delay are multiplied by the request's total travellers, and the delay is measured from the *desired pickup time* (so it includes the rider's own boarding service duration).
- `per_request` (allocator-style, used by real-time DRT allocator exports): ride time and delay are counted once per request, and the delay is measured from the pickup *departure* (net of the boarding service duration) — exactly `pickup wait + (ride − minimal travel time)`.


### Requests Files

`📁Instances/<area>/instances/start_<start time>/duration_<duration>/max_delay_<max delay>/requests.csv`

Request file contains the list of requests $R$ with a header defining the following columns (order does not matter). The core columns are:

- `destination`: the id of the destination location of the request.
- `id`: request id. If not provided, the request id is set to the index of the request in the file (starting from 0).
- `origin`: the id of the starting location of the request.
- `time`: the desired pickup time of the request. The cell may be left empty only when `required_arrival_time` is set (a pure-deadline, ALAP request): the consumer then derives the earliest departure as `max(request_time, required_arrival_time − direct travel time − service_time)`, with the `request_time` term dropped when that column is absent.

All further columns are optional. Attribute columns:

| column | meaning |
| --- | --- |
| `service_time` | boarding/alighting time at both stops of this request (seconds); empty: the instance-wide `service_time` of the [configuration file](#instance-configuration-file), default 0 |
| `pickup_service_time` | boarding time at the pickup (seconds); empty: the request's `service_time` |
| `dropoff_service_time` | alighting time at the drop-off (seconds); empty: the request's `service_time` |
| `passengers_standard` | passengers occupying one `standard` slot each (default 1) |
| `passengers_wheelchair` | passengers occupying one `wheelchair` slot each (default 0) |
| `passengers_electric_wheelchair` | passengers occupying one `electric_wheelchair` slot each (default 0) |
| `passengers_stroller` | passengers occupying one `stroller` slot each (default 0) |
| `passengers_children_in_seat` | children in child seats: each occupies one `standard` slot AND one child-seat unit (default 0) |
| `exclusive` | 0/1: an exclusive request may not share the vehicle with other requests (default 0) |
| `request_time` | The time the request arrived to the system. Only relevant for dynamic DARP.
| `required_equipment` | semicolon-separated equipment names the vehicle must carry (e.g. `ramp;low_floor`) |
| `required_vehicle_id` | index of the only vehicle allowed to serve this request |
| `required_arrival_time` | latest allowed drop-off arrival; arriving more than the earliness budget *before* it is also invalid (symmetric earliness bound) |
| `max_earliness` | earliness budget before `required_arrival_time` (seconds); empty = inherit the request's `max_travel_delay` (the historical behaviour), `-1` = earliness unbounded (the deadline itself stays in force) |
| `walk_to_origin_m`, `walk_from_dest_m` | walking distances checked against `max_walking_distance` (metres) |

The slot types the `passengers_*` columns refer to are defined by the vehicles' seating configurations, see [Vehicles Files](#vehicles-files).

Constraint override columns — `max_delay`, `max_travel_delay`, `max_pickup_delay`, `max_ride_time`, `max_walking_distance` — override the instance-wide baselines from the [configuration file](#instance-configuration-file) and use this convention per cell:

- empty: inherit the config baseline,
- a number: override the baseline for this request (0 is a legitimate limit); interpreted in the baseline's mode (seconds for absolute, factor for relative),
- `-1` (or `off`): the constraint is disabled for this request.

The legacy format has a 3(4) tab-separated columns:

- `time_ms` - a request time in milliseconds from the start of the day $t$
- `origin` - index of the origin node $o$. Used for indexing into the distance matrix 
- `dest` - index of the destination node $d$
- `min_travel_time` (optional) - direct, minimal travel time in seconds between origin and destination nodes

Legacy files may additionally carry a slot-type column (`STANDARD_SEAT`, `WHEELCHAIR`, `ELECTRIC_WHEELCHAIR`, `SPECIAL_NEEDS_STROLLER`) and a required vehicle id; both are translated to the unified model on load.


### Vehicles Files
`📁Instances/<area>/instances/start_<start time>/duration_<duration>/max_delay_<max delay>/vehicles.csv`

Vehicle file contains the definition of the vehicles $V$. There are three possible formats of the vehicles file:

- standard csv file with a header row - this should be the preferred format
- two column `<tab>` separated file with no header row - legacy format used in the dataset
    - only the first two data fields (starting node and capacity) are supported
- json file - if structured configuration of vehicles is needed

Seating is described by **configurations**: alternative interior layouts, each a mapping of slot type (`standard`, `wheelchair`, `electric_wheelchair`, `stroller`) to the number of slots. Every passenger occupies one slot of their exact type; at every stop the onboard load must fit within at least one configuration. The fitting configuration may differ from stop to stop — configurations model shared physical spots (e.g. one bay taking either a stroller or a wheelchair), so the active layout can change mid-operation as passengers board and alight (a rider may be asked to take a different seat of the same type). Substitutability is expressed by listing the alternatives explicitly: a bay that takes a manual wheelchair as well as an electric one is two configurations, `{"wheelchair": 1}` and `{"electric_wheelchair": 1}`. Simple vehicles need none of this: a plain `capacity` is sugar for a single all-`standard` configuration.

```json
{
  "id": 0,
  "position": 3,
  "configurations": [
    {"standard": 4},
    {"standard": 2, "wheelchair": 1}
  ],
  "child_seats": 1,
  "equipment": ["ramp"]
}
```

In JSON and csv format, the order of the fields is not important. Only `position` and a seating definition (`capacity` or `configurations`) are required; operation window bounds accept plain integers (seconds, same timestamp convention as request times) in addition to datetime strings. The data fields are as follows:

| field | meaning |
|---|---|
| `position` | vehicle starting node $s$ (first column in the legacy format); legacy JSON files may use `station_index` into `station_positions.csv` instead |
| `capacity` | vehicle capacity $c$ (second column in the legacy format): sugar for a single all-`standard` configuration `[{"standard": N}]`; mutually exclusive with `configurations` |
| `configurations` | alternative seating layouts as slot-type → count mappings (see above) |
| `child_seats` | child-seat equipment units; a child seat mounts on a `standard` slot, so each child in a seat consumes one standard slot and one unit (default 0) |
| `equipment` | list of named equipment flags matched against the requests' `required_equipment` (superset check, not consumed) |
| `operation_start` | the start time of the vehicle operation; can be instead set globally in the instance configuration file |
| `operation_end` | the end time of the vehicle operation |
| `max_drive_time` | maximum total driving time over the plan (seconds) |
| `max_drive_time_without_pause` | maximum continuous driving time (seconds) |
| `min_pause` | idle time at a stop (waiting + service) that resets the continuous driving counter (seconds) |
| `return_to_depot` | per-vehicle override of the instance-level setting (bool) |
| `cost_return_to_depot` | the vehicle physically returns to its depot, so the return leg is included in the COST components (travel time, distance, plan duration), but no constraint requires the return — the leg is not checked against the operation window or driver rules (bool, default false; irrelevant when `return_to_depot` already applies) |

Legacy JSON files may describe seating via `slots` (`[{"type": "WHEELCHAIR", "count": 1}, ...]`) or enum-keyed `configurations`; both are translated to the unified model on load.

A concrete example of an instance path is `Instances/NYC/instances/start_18-00/duration_05_min/max_delay_03_min/`.

### Distance Matrix - the travel time model

`🗎 Instances/<area>/dm.hd5`
  
The travel time model $f_t(l, l')$ that determines the shortest travel time between any two nodes $l$ and $l'$ has a form of distance matrix and is shared by all instances in the same area. 
Since, for some areas, the matrix is quite large, it is saved using the [`hdf5`](https://www.hdfgroup.org/solutions/hdf5/) format. To load the distance matrix into Python, use [`h5py` python package](https://www.h5py.org/). The loading of the distance matrix is implemented in the [`MatrixTravelTimeProvider.from_hdf`](https://github.com/aicenter/Ridesharing_DARP_instances/blob/main/python/darpinstances/instance.py#L62). Method [`get_travel_time(from_index, to_index)`](https://github.com/aicenter/Ridesharing_DARP_instances/blob/main/python/darpinstances/instance.py#L73) implements the access to the distance matrix and is equivalent to $f_t(l, l')$

Note that most algorithms require the distance matrix to satisfy the triangle inequality. This means that for all nodes $ a, b, c $ in the distance matrix, the following inequality must hold:
$$
d(a, c) \leq d(a, b) + d(b, c)
$$

In real-world, this always holds. However, your data may be corrupted. To check if the triangle inequality holds for your distance matrix, you can use the `check_triangle_inequality.py` script.
```bash
python python/scripts/check_triangle_inequality.py <path_to_distance_matrix>
```


### Instance Interpretation and Usage

Two delay constraints coexist; when both are enabled, the more restrictive one binds:

- **`max_delay`**: anchored to the **desired pickup time**. It is expressed through the derived per-action maximum times as described below (window-based).
- **`max_travel_delay`**: anchored to the **actual pickup**. It bounds `ride time − minimal travel time`, where the ride is measured from the pickup *departure* (after service) to the drop-off *arrival*. Because the bound moves with the actual boarding time, it is checked during the plan walk and cannot be expressed as a static window.

The *maximum delay* (the `max_delay` budget) for each request should be interpreted as follows:

1. if `max_delay` (or its deprecated alias `max_travel_time_delay`) is provided:
    1. if `mode` is `absolute`, the maximum delay is equal to `max_delay.seconds`
    2. if `mode` is `relative`, the maximum delay is equal to `max_delay.relative` * *minimal travel time*
1. else, if `max_prolongation` is provided, the maximum delay is equal to `max_prolongation`
1. else, the maximum delay is 0.

The same `mode`/`seconds`/`relative` interpretation applies to `max_travel_delay` (the factor multiplies the minimal travel time to give the allowed delay).

The logic for the maximum time for each action is as follows:

- **The latest pickup time**: is equal to *desired pickup time* + `max_pickup_delay` if provided, otherwise, it is equal to *desired pickup time* + the *maximum delay* for the request.
- **The latest dropoff time**: is equal to *desired pickup time* + *minimal travel time* + *maximum delay*, rounded to the nearest second.
  - No `max_pickup_delay` slack is added: a late pickup eats into the delay budget. The window is therefore exactly equivalent to the constraint *actual dropoff* − (*desired pickup time* + *minimal travel time*) ≤ *maximum delay*.
  - Note: before the unified format, the *latest dropoff time* additionally included the `max_pickup_delay` value (a request picked up at its latest pickup time kept its full delay budget). That interpretation existed to keep checking window-only and was dropped in favor of the more natural rule above; re-checking old solutions may therefore flag drop-offs that were previously within the extra slack.

Apart from the configuration above, there can be other fields used for the instance generation. These fields has no effect on the instance itself, and can be safely ignored when using the instances.

The vehicle *operation time* is defined as follows:

- **operation start time**: is equal to `operation_start` if provided, otherwise, it is equal to `vehicles.start_time` field from the instance configuration file.
    - ommiting both `operation_start` and `vehicles.start_time` results in an unrestricted operation start time.
- **operation end time**: is equal to `operation_end` if provided, otherwise unrestricted


### Instance metadata and supporting files
  
In addition to the main instance files, the instance and area folders contain several additional files holding metadata about the instance used for instance generation, visualization, or analysis. The list of the files with their location in the directory tree is below. 
  
```text
📁Instances/
├── 📁NYC/
│   └── ...
├── 📁Manhattan/
│   └── ...
├── 📁DC/
│   └── ...
└── 📁Chicago/
    ├── 🗎 dm.h5                              # Area-specific distance matrix                 
    ├── 📁map/
    │   ├── 🖺 nodes.csv                      # List of nodes present in the area          
    │   ├── 🖺 edges.csv                      # List of edges present in the area       
    │   └── 📁shapefiles/                    # Area shapefiles for visualization
    │       ├── 🗺 nodes.[shx, shp, prh, dbf, cpg]
    │       └── 🗺 edges.[shx, shp, prh, dbf, cpg]
    └── 📁instances/
        ├── 📁start_<time>/
        │   ├── 📁duration_<duration>/
        │   │   ├── 📁max_delay_<delay>/
        │   │   │   ├── 🖺 config.yaml        # Instance generation config file
        │   │   │   ├── 🗎 requests.csv       # Requests file
        │   │   │   ├── 🗎 vehicles.csv       # Vehicles file
        │   │   │   ├── 🖺 sizing.csv         # (optional) - file holding data on the instance sizing process
        │   │   │   ├── 🖺 vehicles_pre_sizing.csv    # (optional) - file holding data on the vehicles before the sizing process
        │   │   │   └── 📁shapefiles/        # Instance shapefiles for visualization
        │   │   │       ├── 🗺 vehicles.[shx, shp, prh, dbf, cpg] 
        │   │   │       ├── 🗺 pickup.[shx, shp, prh, dbf, cpg]
        │   │   │       └── 🗺 dropoff.[shx, shp, prh, dbf, cpg]
        │   │   └── ...
        │   └── ...
        └── ...
```

#### Instance generation config files

`📁 Instances/<area>/instances/start_<start time>/duration_<duration>/max_delay_<max delay>/`

- `🖺 config.yaml` contains metadata used in the instance generation. Notable fields are 
  - `demand:`
    - `min_time` and `demand: max_time` give the interval for the demand used in the instance. The format is `yy-mm-dd HH:MM:SS` in the local timezone.
  - `max_prolongation`: the maximum delay $\Delta$ (in seconds) 
  - `vehicles:`
    - `start_time`: The datetime of the start of the vehicle operation. The format is the same as for the demand interval.
    - `vehicle_capacity` - sets the capacity parameter $c$ for the instance generation
    - `vehicle_count` - sets the number of vehicles for the instance generation
  - `map`: the object for the map configuration
    - `SRID`: The SRID of the map projection. Example: `4326` (GPS)
    - `SRID_plane`: The SRID of the map planar projection. Example: `32618` (UTM zone 18N)
- `🖺 sizing.csv` contains the results of the instance sizing, which is the step in the instance generation process that selects the number of vehicles for the instance so that the solution found by the insertion heuristic can service all requests in the instance. See the article for details. The file uses a comma as a separator and contains three columns with a header:
  - `vehicle_count` - the number of vehicles used at a given step of the sizing process
  - `dropped_requests` - the number of requests that cannot be serviced by the given number of vehicles when solved by the insertion heuristic
  - `interval_size` - the size of the interval-halving step used in the sizing process

`📁 Instances/<area>/map/`
- `🖺 nodes.csv` contains information about processed road network nodes in the area. The file uses `<tab>` as a separator and contains four columns with a header:
  - `id` - node index in the distance matrix
  - `db_id` - node id in the database that was used for the  instance generation
  - `x` - node x coordinate in the map planar projection 
  - `y` - node y coordinate in the map planar projection
- `🖺 edges.csv` contains information about processed road network edges in the area, including the speed. The file uses `<tab>` as a separator and contains six columns with a header:
  - `u` - from node `id`
  - `v` - to node `id`
  - `db_id_from` - from node `db_id`
  - `db_id_to` - to node `db_id` 
  - `length` - length of the edge in meters
  - `speed` - speed of the edge used in travel time calculations, in km/h.

#### Visualization files

Contains area and instance files for visualization in e.g. [Q-GIS](https://www.qgis.org)

`📁 Instances/<area>/map/shapefiles/`

- `🗺 nodes.[shx, shp, prh, dbf, cpg]`
- `🗺 edges.[shx, shp, prh, dbf, cpg]`

`📁 Instances/<area>/instances/start_<start time>/duration_<duration>/max_delay_<max delay>/shapefiles/`

- `🗺 vehicles.[shx, shp, prh, dbf, cpg]` - starting vehicle locations
- `🗺 pickup.[shx, shp, prh, dbf, cpg]` - request pickup points
- `🗺 dropoff.[shx, shp, prh, dbf, cpg]` - request dropoff points


### Online mode
By default, an instance is static (offline): all requests are known in advance. With `online_mode.on` in the [instance configuration file](#instance-configuration-file), the instance is online (dynamic):

- a request is known only from its `time` on (the request time is its announcement; the passenger wants to leave immediately),
- a solver re-plans in batches of `online_mode.batch_period` seconds: the batch at time *T* plans all requests announced by *T* (not the ones announced in (*T*, *T* + `batch_period`]) from the states of the vehicles at *T*, and it may change only what happens after *T*: the actions already executed or departing by *T* are fixed. A vehicle that is idle at *T* may be sent anywhere; a vehicle driving to its next node continues there (the travel time matrix has no positions on the edges),
- once a batch assigns a pickup time to a request, that time is promised to the passenger: a later batch may serve the request earlier, but never later. With `online_mode.allow_delay_promised_pickup: true`, any time within the request window stays allowed instead.

Solvers must support the online mode explicitly and refuse an online instance otherwise. The solution of an online instance uses the [solution file](#solution-file) format of the static instances; the solution checker checks the request windows and the plan consistency, not the promises (they depend on the batches of the solver). The `request_time` column of the [Requests Files](#requests-files) is not used by the online mode: the request `time` is the announcement time.

### Dynamic (Online) DARP Instances
The instances in this repository are static; the [online mode](#online-mode) above turns an instance into a dynamic one. In addition, we provide a specification for the state of a fleet in a dynamic DARP, in two schemas:

- `📁 JSON/vehicle_data.schema.json`: data format for state of a single vehicle
- `📁 JSON/vehicle_data_list.schema.json`: data format for the state of the whole fleet (reference to the vehicles data)

### Vehicle Data
Vehicle data object describes the state of a single vehicle. It has the following fields (required fields are in bold):

- **`actual_plan_departure_time`**: the time the vehicle departed from its initial position.
- **`current_plan`**: the current plan of the vehicle.
- **`from_location_index`**: the index of the node the vehicle last departed from (its last executed action, or the next location it was committed to when the current plan was built), or the node it stands at. The vehicle leaves it at the arrival time of the first action of the current plan minus the travel time to that action.
- `next_location_index`: the index of the next node on the path of the vehicle; it lies on the shortest path from the `from_location_index` node to the first action of the current plan.
- `onboard_request_indices`: list of indices of the requests currently onboard the vehicle
- **`vehicle_index`**: index of the vehicle in the fleet
- `time_at_next_location`: the remaining time to reach the next location, relative to the current time.

### Vehicles Data List
Vehicles data list object describes the state of the whole fleet. It has the following fields (required fields are in bold):

- `fleet_sizing_vehicles`: list of vehicles in the current solution, in case we minimize the fleet size, instead of working with a given fleet.
- `virtual_vehicle`: Virtual vehicle definition.
- **`vehicle_data_list`**: list of vehicles data objects.


## Results
The results are stored in the `📁 Results/` folder. The folder structure follows a similar pattern as the `📁 Instance/` folder:

```text
📁 Results/<area>/start_<start time>/duration_<duration>/max_delay_<max delay>/<method>/
├── 🖺 config.yaml                   # experiment config file
├── 🗎 config.yaml-solution.json      # results from experiment defined by `config.yaml`
└── 🖺 config.yaml-performance.json  # performance metrics from experiment defined by `config.yaml`
```

The `<method>` folders are `ih` for [Insertion Heuristic]() and `vga` for [Vehicle Group Assignment method](https://www.pnas.org/doi/10.1073/pnas.1611675114). 


### Solution file
The solution is stored in `🗎 config.yaml-solution.json` and contains the following fields:

`🗎 config.yaml-solution.json`
- `cost` - total [generalized cost](#generalized-cost-model-cost-config-section) of the solution, a real number: the sum of the plan costs. Under the default cost weights it equals the total travel time of all vehicles in seconds.
- `cost_minutes` - `cost / 60`, rounded to whole minutes (legacy convenience field).
- `cost_components` - optional [per-component breakdown](#per-component-breakdown-cost_components) of `cost`; the same object may be present in each plan.
- `dropped_requests` - list of requests that were dropped in this solution.
- `plans` - list of vehicle plans; each plan contains a list of actions determining which requests are served by the given vehicle and in which order.
- `plan_count`, `total_driving_time`, `total_service_time`, `total_waiting_time`, `total_passenger_delay`, `total_passenger_ride_time` - optional summary fields: the number of plans, the split of the duration of all plans into driving, service and waiting (see below), the sum of the drop-off delays and the sum of the ride times of the requests, all in seconds.
- `feasible` - optional; `false` marks the output of a solver that found no solution, which has no other fields (the JSON schema describes feasible solutions only).

Each action of a plan has an `arrival_time`, a `departure_time` (never earlier than the arrival) and the `action` itself with an `id`, a `type` and a `position`. The action types are:

- `pickup` and `drop_off`: the service actions of a request, with the `request_index`, the time window (`min_time`, `max_time`) and the `service_duration`. The departure time is the end of the service.
- `wait`: the vehicle stands at the node without serving a request, e.g., after a drop-off until it has to leave for its next request. The departure time is the time the vehicle leaves the node.
- `reroute`: the vehicle passes the node where it leaves its previous route after a change of plan (in the [online mode](#online-mode)). The vehicle does not stop, so the departure time equals the arrival time.
- `depot`: the vehicle is at its depot at the start or at the end of the plan.

The `wait` and `reroute` actions have no request and no properties beyond the `id`, the `type` and the `position`; they differ only by the type. Their ids are a counter assigned by the solver, unique among all actions of the instance and the solution.

The actions describe the whole movement of the vehicle, so that it can be reconstructed from the plan: the vehicle drives only between the departure from an action and the arrival at the next one, along the shortest path. The arrival time at an action therefore equals the departure time from the previous action (for the first action, the departure time of the plan) plus the travel time between the two nodes. All other time is spent at the node of an action, between its arrival and its departure, which gives the three parts of the plan duration: the driving time (between the actions), the service time (the service durations) and the waiting time (the rest of the time at the actions).

All locations in the solution file are node IDs from the road network. The node IDs are the same as in the `🖺 nodes.csv` file in the instance folder. All times are in seconds from the start of the day.

A complete description of the solution format is given by the [JSON schema](JSON/solution.schema.json) in this repository.

### Solution file in the HDF format
The JSON solution of a large instance is hundreds of megabytes (about 300 MB for 270 000 requests). The same solution can be stored in an HDF5 file, `🗎 config.yaml-solution.h5`, which holds the same fields in tables and is tens of times smaller (about 7 MB for that solution) and faster to read. The format of a solution file is given by its extension: `.h5`, `.hdf5` and `.hdf` mean HDF, anything else JSON. All tools of this repository (the [solution checker](#solution-checker), the result loaders) read both.

The layout (format version 2, stored in the `format_version` attribute of the file; the version 1 lacks the action types `wait` and `reroute` and the attributes `total_waiting_time` and `total_service_time`, and is read the same way):

- attributes of the file: `feasible` and, for a feasible solution, `cost`, `cost_minutes`, `total_passenger_delay`, `total_passenger_ride_time`, `total_driving_time`, `total_waiting_time`, `total_service_time`, `plan_count`, one `cost_component_<name>` per component of `cost_components`, and `problem` (present only for fleet sizing, as in the JSON format). Of an infeasible solution, only `feasible` is stored.
- group `virtual_vehicle` (only when the solution uses a virtual vehicle) with the attributes `capacity`, `time_to_start` and `vehicle_count`.
- table `plans`, one row per plan: `cost`, `vehicle_index` (-1 = the virtual vehicle), `departure_time`, `arrival_time`, `action_count` and one `cost_component_<name>` column per cost component of the plans.
- table `actions`, one row per action, the actions of all plans one after another in the order of the plans: the rows of a plan are the `action_count` rows following the rows of the previous plans. Columns: `arrival_time`, `departure_time` and the fields of the action: `id`, `request_index` (-1 for an action without a request), `type` (an HDF5 enumeration with the names `pickup`, `drop_off`, `depot`, `wait`, `reroute`), `position` (node index), `min_time`, `max_time`, `service_duration` (the last three are zero for `wait` and `reroute`, which have no time window and no service).
- table `vehicles`: `index`, `capacity`, `initial_location` (node index, -1 = none). It holds the vehicles the plans refer to by `vehicle_index`; for fleet sizing, it is the `vehicles` list of the JSON format.
- table `dropped_requests`: `index`, `min_travel_time` and the fields of the pickup and the drop-off action as `pickup_<field>` and `drop_off_<field>` (`id`, `position`, `min_time`, `max_time`, `service_duration`).

The tables are one-dimensional datasets of a compound type, compressed by the shuffle and deflate (gzip) filters built into HDF5, so any HDF5 tool reads them (`h5dump`, `h5ls`, HDFView, h5py). Positions are stored as node indices; a solution with other positions (coordinates) can only be stored as JSON.

A list of plans (e.g. the `pooling_plans` file of the rolling-horizon VGA chaining solver, a JSON array of plans) has the HDF form with the same `plans`, `actions` and `vehicles` tables and the `virtual_vehicle` group.

In Python, the module `darpinstances.solution_hdf` works with the format:

- `load_solution_data(path)` loads a solution of either format as the dictionary of the JSON format,
- `load_solution_tables(path)` returns the attributes and the `plans` and `actions` tables of an HDF solution as data frames, which is the fast way to analyze a large solution,
- `save_solution_hdf(solution, path)` writes the dictionary to an HDF file.

The script [`convert_solution_format.py`](python/scripts/convert_solution_format.py) converts solutions and plan lists between the formats, a single file or a whole directory tree, and verifies every converted file against its source:

```bash
# shrink all results below a directory
python python/scripts/convert_solution_format.py <results dir> --to hdf --remove-source
# get the JSON of one solution to read it in a text editor
python python/scripts/convert_solution_format.py config.yaml-solution.h5 --to json
```

### Solution meta-data
There are two files with meta-data for the solution, `🖺 config.yaml` and `🖺 config.yaml-performance.json`

`🖺 config.yaml` file contains the experiment configuration, such as the relative path to the instance, method-specific configuration and so on. 

`🖺 config.yaml-performance.json` file contains logged information on the run of the solver. The JSON has the following fields

- `total_time` - total time of the solver run in seconds
- `peak_memory_KiB` - peak memory usage of the solver in KiB
- `solver_stats`- solver-specific statistics, if available. For example, for the VGA method, `group_generation_time` and `vehicle_assignment_time` are logged separately.


## Implementation Details of the provided instances

### Fleet Sizing
The sizing of the instances is performed with the insertion heuristic (IH): 

1. We find the lowest number of vehicles for an instance for which the IH solution drops 0 requests. 
2. We multiply this number by 1.05, adding a buffer of 5% of vehicles. 

This number is then used in all the experimental results.


### Public Datasets used in the creation of the instances
The following data sources were used to generate demand and travel time data:

| Area                        | Demand Dataset                                                                                     | Zone Dataset                          | Request times |
|-----------------------------|----------------------------------------------------------------------------------------------------|---------------------------------------|---------------|
| New York City and Manhattan | [NYC Taxi and Limousine Commission](https://www1.nyc.gov/site/tlc/about/tlc-trip-record-data.page) | [NYC taxi zones]()                    | exact         |
| Chicago                     | [City of Chicago](https://data.cityofchicago.org/Transportation/Taxi-Trips/wrvz-psew)              | [Census tracts and community areas]() | generated     |
| Washington, DC              | [City of Washington, DC](https://opendata.dc.gov/search?q=taxi%20trips)                            | [Master Address Repository]()         | generated     |




## Create Your Own Instances
The steps to create your own instances are:

1. clone and locally install the [road-graph-tool](https://github.com/aicenter/road-graph-tool) package (so far, we are unable to keep the PyPI version up to date),
1. clone and locally install the package for this repository: `pip install -e <clone dir>`,
1. prepare the configuration files for the database server. See the [configuration section](#configuration) for details.
1. If you are starting with a fresh database, you need to install the SQL tables, functions, etc. For that, call `python python/scripts/install_sql.py <path_to_road-graph-tool_config_file>`. The same is available from Python as `darpinstances.sql_install.install_sql(config=..., db=...)`.
1. Use your custom code to import zone and demand data to the database. See the [zone and demand import section](#zone-and-demand-import) for details.
1. Call `python python/scripts/main.py <path_to_YAML_config_file>`. This script calls both the main pipeline of Road Graph Tool and the processing steps for the instance creation.


### Granting a user the minimal privileges to run the instance creation
To let another existing database role import demand, call `python python/scripts/grant_privileges.py <path_to_road-graph-tool_config_file> <role>` with a config connecting as a user who can grant the privileges (e.g., the owner of the tables). This also grants the Road Graph Tool privileges.

### Zone and Demand Import
For each data source, the zone and demand input format is different. Therefore, we cannot provide a generic code for the import. However, you can find the example code for the import in the [demand cell script](python/nb/demand.py).


#### Zone processing
Typically, origin and destination locations in the demand datasets are provided as some area IDs, instead of the actual coordinates. To sample the actual coordinates, we need first import zone data to the database. To do that, you need to:

1. if the type of your zones is not present in the `zone_types` table, first insert the new zone type,
1. get the ID (database ID) for the correct zone type,
1. insert the zones into the `zones` table using the columns provided by the zone dataset provider and the database ID from the previous step.
    - You can find the example code for this step in the [demand cell script](python/nb/demand.py)


#### Demand filtration and processing
To import the demand, you typically need to:

1. download the demand dataset,
1. filter the data you actually need,
1. add a new record to the `demand_datasets` table, or find the right `id` for the existing dataset, if you want to use it,
1. convert the data to the format corresponding to the `demand` table in the database,
1. and finally, insert the data into the `demand` table.


## Instance Creation Configuration
The methodology for the instance creation is described in the article. The process is divided into the following steps:

![FlowChart_v3-1.png](figures%2FFlowChart_v4.png)

Both Road Graph Tool and this repository use the same `YAML` configuration, so you are supposed to use the same configuration file for both. The Instance Creation Process is composed of steps, where each step has its own `YAML` object in the configuration file.

The travel time model (blue in the flow chart) is created by the [road-graph-tool](https://github.com/aicenter/road-graph-tool). Please refer to the [Road Graph Tool configuration](https://github.com/aicenter/road-graph-tool#configuration)) for details on how to configure the network processing steps.
The remaining steps (green) are handled by the code in this repo, which also includes high-level scripts for the instance creation process. For guidance on how to configure the instance creation steps, please refer to the following sections.


### Demand area generation
`demand_area_generation`

An area determines both the road network of the instances and the demand that is used. An administrative boundary is rarely a good area: its shape is not convex, so the shortest path between two of its parts may lead outside of it, and fast arterial roads often lie just behind it. Such an area covers the demand, but not the roads needed to travel between the requests, so the travel times computed on its road network are longer than the real ones.

This step therefore creates the area from the demand: it is the convex hull of all zones with demand, enlarged by a buffer. The area is computed by the SQL function [`get_area_for_demand`](SQL/README.md#get_area_for_demand) and inserted into the `areas` table. The step runs before the Road Graph Tool pipeline, and all following steps of the same run (including the road network import) use the new area instead of the top-level `area_id`. As with the `area_insert` step of the Road Graph Tool, deactivate the step once the area is created.

A zone is used if at least `min_requests_in_zone` requests of the selected demand start or end in it. A request that starts and ends in the same zone counts twice. Raise the limit to leave out zones with marginal demand, which would otherwise stretch the hull.

The step requires the top-level `srid`: the projected coordinate system in which the hull and the buffer are computed.

Configurable parameters:

- `name`: the name of the new area.
- `description`: the description of the new area. Optional.
- `area_id`: the id of the new area, which must not exist yet. Default is the top-level `area_id`; if neither is set, the id is generated by the database.
- `demand_datasets`: the array of demand dataset IDs.
- `zone_types`: the array of zone type IDs. Only the zones of these types are used.
- `buffer_meters`: the width of the buffer around the convex hull. Default is 1000, the maximum is 32767.
- `min_requests_in_zone`: the minimum number of request origins and destinations in a zone. Default is 1.
- `start_time`, `end_time`: optional limits of the request time (`demand.origin_time`), both inclusive.
- `center_point` (`longitude`, `latitude`) and `max_distance_from_center_point_meters` (default 10000): if the center point is set, only the zones up to the given distance from it are used.

The SQL function and its Python caller are tested against a real database by [`python/tests/test_demand_area_db.py`](python/tests/test_demand_area_db.py), see the [speed calibration](#speed-calibration) for the test database setup.


### Speed calibration
`speed_calibration`

The travel time model uses the posted speeds of the roads, which are faster than the real traffic. This step calibrates one speed factor for the whole area from the recorded trip durations of the demand, so that the travel times on the road network match the recorded trip durations in total. The factor is the value for the `dm_generator.speed_factor` parameter of the Road Graph Tool, which multiplies all edge speeds when the distance matrix is generated.

The demand is recorded between zones, not between exact locations. Therefore, each zone is represented by one road network node, and the network travel time of a trip is the travel time between the representative nodes of its origin and destination zones. The representative node is selected from the nodes used for the [request location generation](#request-location-generation) that lie within a circle around the zone centroid (half the radius of a circle with the area of the zone): the node with the highest minimum of in-degree and out-degree, the nearest to the centroid on ties. If there is no such node in the circle, the node of the zone nearest to the centroid is used.

A trip is used for the calibration if

- it has a recorded duration (`destination_time` in the `demand` table),
- its origin and destination zones differ and both have a representative node,
- its recorded duration is between `min_duration_minutes` and `max_duration_minutes`, and
- the ratio of its recorded duration to its network travel time is between `min_ratio` and `max_ratio`.

The speed factor is the sum of the network travel times of the used trips divided by the sum of their recorded durations.

The step requires the area graph contracted with posted speeds (`contraction.speed_source: posted`) and the top-level `srid`. The result is logged and written to `speed_calibration.yaml` in the export directory (`export.dir`), together with the numbers of used and excluded trips and the mean and median ratio of the recorded duration to the network travel time. The configuration is not modified. The intended workflow is:

1. run the pipeline with the `speed_calibration` step activated and the `dm_generator` step deactivated,
2. set the reported factor as `dm_generator.speed_factor`, activate the `dm_generator` step and run the pipeline again.

Configurable parameters:

- `demand_datasets`: the array of demand dataset IDs used for the calibration.
- `area_id`: the area to calibrate. Default is the top-level `area_id`.
- `start_time`, `end_time`: optional limits of the request time (`demand.origin_time`).
- `zone_types`, `ignored_zones`: optional zone filters, as in the request location generation.
- `min_duration_minutes`, `max_duration_minutes`: limits of the recorded trip duration. Default is 1 and 180.
- `min_ratio`, `max_ratio`: limits of the ratio of the recorded duration to the network travel time. Default is 0.5 and 10.

The SQL functions of this step are tested against a real database by [`python/tests/test_speed_factor_db.py`](python/tests/test_speed_factor_db.py). These tests are skipped unless the environment variable `DARPINSTANCES_TEST_DB_CONFIG` holds the path to a Road Graph Tool config of a test database, which can be created by the Road Graph Tool script `scripts/setup_test_db.sh`. The tests install the SQL of both projects into that database and insert a small fixture, so do not use a database with real data.



### Request location generation
`demand_position_sampling`

The implemented sampling sample origin and destination locations independently. It is a uniform sampling across all nodes in the zone of the origin/destination.

If no road network nodes are found in the zone, the sampling is performed in the neighboring zones.

Only the zones that have at least 50% of their area inside the target area (specified by `area_id`) are considered.

Configurable parameters:

- `demand_datasets`: the array of demand dataset IDs to sample from. Default is all demand datasets.
- `trip_location_set`:
    - if specified as string, it is the name of the trip location set to use
    - if specified as integer, it is the ID of the trip location set to use


### Request time generation
`trip_time_sampling`

The implemented sampling generates request times only for demand requests that already have sampled positions in the configured `trip_location_set`. It can either sample around each request's `demand.origin_time`, or sample inside a fixed time interval for demand rows where `origin_time` is unknown.

Configurable parameters:

- `trip_location_set`: integer ID of the existing trip location set used to select requests with sampled positions.
- `trip_time_set`:
    - if specified as string, it is the name of a new trip time set to create
    - if specified as integer, it is the ID of the existing trip time set to use
- `time_mode`: supported values are `around_origin_time` and `between_times`; default is `around_origin_time`.
- `distribution`: supported values are `uniform` and `truncated_normal`.
- `time_resolution_minutes`: full sampling window around `demand.origin_time` in `around_origin_time` mode; for example, `60` samples within plus/minus 30 minutes.
- `sample_start_time`, `sample_end_time`: required in `between_times` mode; generated request times are sampled inside this interval.
- `std_dev_minutes`: optional standard deviation for `truncated_normal`; when omitted, it defaults to one sixth of the active sampling window.
- `demand_datasets` or `dataset_ids`: optional array of demand dataset IDs to sample from.
- `filter_start_time`, `filter_end_time`: optional selection bounds applied to `demand.origin_time`. The old names `start_time` and `end_time` are still accepted as aliases for these filter bounds.


### Demand export
`demand_export`

Exports selected demand from the database to the instance request format by calling the existing demand generation/export code in load mode. The step uses sampled positions from `trip_locations` and, if configured, sampled request times from `trip_times`.

The export maps database node IDs from `trip_locations` to instance/DM node indices using the `db_id` column in `nodes.csv`.

Configurable parameters:

- `instance_dir` (optional): output directory for generated files. If not provided, the instance generation config directory is used.
- `filepath` (optional): request file path. If not provided, the `<instance_dir>/requests.csv` file is used.
- `demand_datasets`: demand dataset IDs to export.
- `trip_location_set`: sampled position set ID.
- `trip_time_set`: sampled time set ID.
- `filter_start_time`, `filter_end_time` (optional): time bounds.


### Vehicle generation
`vehicle_generation`

Generates `vehicles.csv` from expected demand origin areas. The SQL function samples origin zones weighted by selected demand count, then samples valid road-network nodes from those zones. Python maps the sampled database node IDs to the continuous instance node IDs using the `db_id` column in `nodes.csv`.

The step inherits `area_id`, `demand_datasets`, `trip_location_set`, `trip_time_set`, `filter_start_time`, `filter_end_time`, `instance_dir`, and `save_shp` from `demand_export` when they are not specified directly.

Configurable parameters:

- `vehicle_count` (optional): exact number of vehicles to generate.
- `vehicle_to_request_ratio` (optional): used when `vehicle_count` is not provided; the count is `ceil(selected_request_count * vehicle_to_request_ratio)`.
- `vehicle_capacity`: vehicle capacity. If omitted, `vehicles.vehicle_capacity` is used.
- `zone_types` (optional): zone types used for origin-zone sampling.
- `seed` or `random_seed` (optional): PostgreSQL random seed in the range `[-1, 1]`; default is `0.123`.

Example:

```yaml
vehicle_generation:
  activated: true
  vehicle_count: 100
  vehicle_capacity: 4
```


### Short-trip pruning
`short_trips_pruning`

Prunes short requests from `requests.csv` as a final file-based step. The step creates `requests.csv.before_short_trip_pruning` and then overwrites `requests.csv` with the pruned demand. If the backup already exists, the step fails to prevent repeated pruning of the same file.

Trip distance is estimated from the distance matrix travel time using the same constant-speed fallback used when generating travel-time matrices without per-edge speed data: `distance_m = travel_time_seconds * 14`.

Configurable parameters:

- `bins`: ordered list of pruning bins. Each bin has `threshold` in meters and `ratio` of trips to discard.
- `filepath`, `requests_filepath`, or `requests_file` (optional): request file to prune. If omitted, the step uses the exported instance config demand filepath, then demand export filepath, then `<instance_dir>/requests.csv`.
- Distance matrix path is resolved by Road Graph Tool rules: root-level `dm_filepath`, or `<export.dir>/dm.csv` / `<export.dir>/dm.h5` based on `dm_generator.output_format`.
- `seed` or `random_seed` (optional): random seed for reproducible pruning; default is `0`.
- `speed_mps` or `speed_kmh` (optional): override for converting travel time to distance; default is `14 m/s`.

Example:

```yaml
short_trips_pruning:
  activated: true
  bins:
    - threshold: 200
      ratio: 1.0
    - threshold: 1609
      ratio: 0.81
    - threshold: 8045
      ratio: 0.19
```


### Instance config export
`instance_config_export`

Writes the instance `config.yaml`. All path-like fields in the exported YAML are written relative to the exported config file location.

Configurable parameters:

- `filepath`: output YAML file. Defaults to `<demand_export.instance_dir>/instance.yaml`.


## Graph Editor
For creating small instances by hand (e.g., for testing or illustration), we provide a [simple web-based GUI tool](https://fido.ninja/darp-instances-editor/). In the editor, you can draw a road graph with travel times, place vehicles and requests on its nodes, and export the result as an instance in the format described in the [Instances](#instances) section (`config.yaml`, `requests.csv`, `vehicles.csv`, and `dm.csv`). Existing instances of a reasonable size can be imported as well. 

The editor also supports vehicle states: requests can be placed onboard a vehicle, and vehicles can be positioned along an edge. If used, the vehicle states are exported to an additional `vehicle_data.json` file in the format described in the [Dynamic (Online) DARP Instances](#dynamic-online-darp-instances) section. 

Additionally, a solution for the instance can be composed manually and exported to a JSON [solution file](#solution-file).

### Local run
The editor code is located in [`web/graph-editor`](web/graph-editor). To run it locally instead (requires [Node.js](https://nodejs.org/)):

```bash
cd web/graph-editor
npm install
npm run dev
```

Then open the URL printed in the console in your browser.


### Headless instance builder
Small instances can also be produced without the GUI, e.g., by an LLM or a test script. The builder takes an *instance spec*: a JSON file describing the road graph with travel times, the vehicles and the requests (schema: [`JSON/instance_spec.schema.json`](JSON/instance_spec.schema.json)). It validates the spec, derives the distance matrix from the edges, writes the instance files, and renders a picture of the instance with the graph editor running in a headless browser.

The builder runs as a public, best-effort HTTP service at <https://mi.fido.ninja>, so nothing needs to be installed:

- `POST https://mi.fido.ninja/instances` with the spec as JSON body (`Content-Type: application/json`) returns `{ ok, files, png, counts, warnings }`: `files` maps the file names to their contents, `png` is the base64-encoded picture (`null` with `?png=0`, or on a render failure, which is then described in `pngError` and makes `ok` false). An invalid spec gives HTTP 400 with the same `{ ok: false, stage, errors }` object the CLI prints.
- With `Accept: application/zip`, the response is `instance.zip` with all files and the picture (the GUI export format).
- `GET https://mi.fido.ninja/schema` returns the spec schema; `GET https://mi.fido.ninja/` is a copy of the graph editor.
- Limits: 1 MiB body, at most 200 nodes, 2000 directed edges, 100 vehicles and 500 requests per spec. The service scales to zero when unused, so the first request after a pause takes a few seconds. There is no authentication; please do not script bulk generation against it.

```bash
curl -s -X POST "https://mi.fido.ninja/instances" -H "content-type: application/json" --data @spec.json
curl -s -X POST "https://mi.fido.ninja/instances" -H "content-type: application/json" -H "accept: application/zip" --data @spec.json -o instance.zip
```

```python
import base64, json, pathlib, urllib.request
req = urllib.request.Request("https://mi.fido.ninja/instances", data=pathlib.Path("spec.json").read_bytes(),
                             headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req) as response:
    result = json.load(response)
out = pathlib.Path("out"); out.mkdir(exist_ok=True)
for name, text in result["files"].items():
    (out / name).write_text(text)
if result["png"]:
    (out / "instance.png").write_bytes(base64.b64decode(result["png"]))
```

Example spec ([`web/graph-editor/examples/small-darp.json`](web/graph-editor/examples/small-darp.json)):

```json
{
  "nodes": [
    { "id": 0, "x": 0, "y": 0 }, { "id": 1, "x": 1, "y": 0 },
    { "id": 2, "x": 2, "y": 0 }, { "id": 3, "x": 1, "y": 1 }
  ],
  "edges": [
    { "from": 0, "to": 1, "travel_time": 120, "bidirectional": true },
    { "from": 1, "to": 2, "travel_time": 90, "bidirectional": true },
    { "from": 1, "to": 3, "travel_time": 60, "bidirectional": true },
    { "from": 3, "to": 2, "travel_time": 200 }
  ],
  "vehicles": [
    { "position": 0, "capacity": 4 },
    { "position": 1, "capacity": 2, "en_route_to": 2, "remaining_time": 30, "onboard": [{ "request": 1 }] }
  ],
  "requests": [
    { "id": 0, "origin": 0, "destination": 2, "time": 0 },
    { "id": 1, "origin": 1, "destination": 3, "time": 0 },
    { "id": 2, "origin": 3, "destination": 0, "time": 300 }
  ],
  "settings": { "problem": "DARP", "max_delay_seconds": 300 }
}
```

| field | meaning |
|---|---|
| `nodes[].id` | node index; the ids must be exactly `0..n-1` |
| `nodes[].x`, `nodes[].y` | position in the picture in layout units (`settings.layout_unit_px` pixels, default 256; `y` grows downwards). Either all nodes have a position or none, in which case the graph is laid out automatically |
| `edges[]` | directed road segments `from → to` with `travel_time` in seconds; `bidirectional: true` adds the opposite edge too. The distance matrix is the all-pairs shortest travel time |
| `vehicles[]` | the array index is the vehicle index. `position` is the vehicle node, `capacity` its seats. An en-route vehicle gives `en_route_to` (target node of the edge it is on) and `remaining_time` (seconds left on that edge). `onboard` lists the requests it carries, optionally with their `pickup_time` (default: picked up as late as possible) |
| `requests[]` | `id`, `origin`, `destination` (node indices, must differ) and the desired pickup `time` in seconds |
| `settings` | `problem` (`DARP`, default, or `fleet-sizing`: no `vehicles.csv`, vehicles go to `vehicle_data.json`), `max_delay_seconds` (written as absolute `max_delay`), `current_time` (seconds; default derived from the onboard requests, written as the vehicles' `operation_start`), `layout_unit_px` |

Checks beyond the schema report, e.g., unknown node references, duplicate edges, requests onboard two vehicles or exceeding the capacity, en-route vehicles without the edge, and onboard requests whose vehicle could not have reached its position. Unreachable requests and zero travel times are warnings.

#### Running the builder yourself
The same builder is available as a command-line tool in [`web/graph-editor`](web/graph-editor) (requires [Node.js](https://nodejs.org/)):

```bash
cd web/graph-editor
npm install
npx playwright install chromium   # once; on Linux also: npx playwright install-deps chromium
npm run build-instance -- examples/small-darp.json --out ../../my-instance
```

The output directory then contains `config.yaml`, `requests.csv`, `vehicles.csv` (DARP only), `dm.csv`, `vehicle_data.json` (only with vehicle state: en-route vehicles or onboard requests) and `instance.png`. The command prints one JSON summary to stdout: on success the written files, element counts and warnings; on an invalid spec the `stage` (`schema` or `semantic`) and the list of `errors`. Exit codes: 0 success, 1 invalid spec (nothing written), 2 files written but no picture (the error is in `pngError`).

Options:

- `--no-png`: skip the picture; no browser needed.
- `--zip`: additionally write `instance.zip` with all files (the GUI export format).
- `--url <url>`: render in an already running editor (`npm run dev`) instead of starting one.
- `--service <url>`: build through the public service (`https://mi.fido.ninja`) or your own deployment instead of locally; no browser needed.
- `--timeout <ms>` (default 60000), `--viewport <w>x<h>` (default 1600x1000).
- environment `DARP_CHROMIUM_PATH`: use this Chromium/Chrome binary instead of the one installed by Playwright.

From Python, call the builder as a subprocess and parse its stdout:

```python
import json, subprocess
summary = json.loads(subprocess.run(
    ["npm", "run", "--silent", "build-instance", "--", "spec.json", "--out", "out"],
    cwd="web/graph-editor", capture_output=True, text=True, check=False).stdout)
```

The HTTP service lives in [`web/graph-editor/server`](web/graph-editor/server) (`npm run build && npm run serve` starts it locally; the root [`Dockerfile`](Dockerfile) packages it). [`web/graph-editor/DEPLOY.md`](web/graph-editor/DEPLOY.md) describes how the service and the editor are deployed.

## Solution Checker
To check the validity of the solutions, we provide a solution checker implemented in Python in file `darpinstances.solution_checker.py`. It can be used in two ways:

- by running the script from the command line
- be invoking the `check_solution` function from your code


### Command line usage
The script can be run from the command line with the following arguments:

```bash
python darpinstances/solution_checker.py <solution_file> [-i, --instance <instance_path>] [--allow-late-arrival] [--report <file>] [--max-errors <n>]
```

The last line printed to stdout is a JSON verdict: `ok`, `plans_checked`, `failures` (failure class → count), `error_count`, `aborted`, and, for feasible solutions, `cost` with the `reported` total, the `computed` total and the computed per-component breakdown `components` (component key → weighted contribution), and `times` with the split of the plan durations into `driving`, `service` and `waiting` seconds. The exit code is 1 when the solution is not OK. The cost of each plan and of the solution is recomputed from the instance [cost model](#generalized-cost-model-cost-config-section); a mismatch is reported as `PLAN_COST` / `SOLUTION_COST` together with the computed breakdown, and a reported `cost_components` object is validated component by component (`PLAN_COST_COMPONENT` / `SOLUTION_COST_COMPONENT`).

where:

- `<solution_file>` is the path to the JSON solution file to be checked and 
- `<instance_path>` is the path to the YAML instance configuration file. If the instance path is not provided, the script will use the `instance` field from the experiment configuration file named `config.yaml` located in the same directory as the solution file.
- `--allow-late-arrival` accepts action arrivals later than the schedule recomputed from the travel time matrix. By default, the reported arrival time of each action has to equal the departure from the previous action plus the travel time between the two actions. A solver that re-routes a vehicle on its way to an action, or lets it wait between two actions, records this as `reroute` and `wait` actions (see the [solution file](#solution-file)), so its solutions satisfy the rule; the flag is for solutions without these actions. With this flag, a later arrival is accepted, the schedule continues from the reported arrival, and the extra time counts as driving: for the driver limits and in the travel time part of the cost. Arrivals earlier than the recomputed schedule are always rejected. The same option is available as the `allow_late_arrival` argument of the `SolutionChecker` constructor.


## Citation
When using the instances or the code, please cite the following [paper](https://arxiv.org/abs/2305.18859): 

[1] D. Fiedler and J. Mrkos, “Large-scale Ridesharing DARP Instances Based on Real Travel Demand.” arXiv, May 30, 2023. doi: 10.48550/arXiv.2305.18859.

Bibtex entry:
```bibtex
@misc{fiedler2023largescale,
      title={Large-scale Ridesharing DARP Instances Based on Real Travel Demand}, 
      author={David Fiedler and Jan Mrkos},
      year={2023},
      eprint={2305.18859},
      archivePrefix={arXiv},
      primaryClass={cs.AI}
}
```

## License
The code in the repository used to generate the instances is licensed using the [GNU GENERAL PUBLIC LICENSE v3](https://www.gnu.org/licenses/gpl-3.0.en.html).

The dataset is licensed using the [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/) license.
