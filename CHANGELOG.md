# Changelog

## Unreleased

### Code

- added: action types `wait` and `reroute` (actions without a request) in the solution format, so that the movement of a vehicle can be reconstructed from its plan: the time between two consecutive actions is always the travel time between their nodes, and the waiting and the changes of route are actions of their own. The `depot` type is now part of the JSON schema too. The solution loader, the solution checker, the result statistics and the HDF format (format version 2; version 1 is still read) support the new types.
- added: the solution checker reports the split of the plan durations into driving, service and waiting (`times` in the verdict, `SolutionChecker.last_cost.times`); consecutive actions at one node count as one stop for the driver pause (`min_pause`)
- added: the summary fields of a solution (`plan_count`, `total_driving_time`, `total_service_time`, `total_waiting_time`, `total_passenger_delay`, `total_passenger_ride_time`) and `feasible` are part of the JSON schema; `total_waiting_time` and `total_service_time` are new, also as attributes of the HDF format
- fixed: the plan statistics (`darpinstances.results.compute_plan_statistics`) count the requests of a plan by its pickups instead of half of its actions
- changed: JSON schemas of the actions: `JSON/action.schema.json` holds the properties common to all actions (`id`, `type` and `position`, all required), the new `JSON/service_action.schema.json` adds the properties of pickups and drop-offs (`request_index` required), and `JSON/vehicle_plan.schema.json` references them instead of repeating the action definition
- fixed: JSON schemas: a solution without `problem` was validated as a fleet-sizing one (`vehicles` required) and a vehicle without `type` as the virtual vehicle (`virtual_vehicle` required, `index` not required); `JSON/vehicle.schema.json` has an `$id`; the schemas reference each other by relative paths
- added: HDF format of the solution file (`*-solution.h5`): the fields of the JSON solution in compressed tables, tens of times smaller for large solutions. The format is chosen by the file extension; the solution checker and the result loaders read both formats. New module `darpinstances.solution_hdf` (`load_solution_data`, `load_solution_tables`, `save_solution_hdf`, the same for plan lists) and the script `python/scripts/convert_solution_format.py` converting solutions and plan lists between the formats
- added: the SQL installation is available from Python as `darpinstances.sql_install.install_sql`; `python/scripts/install_sql.py` is its command line interface
- fixed: the instance loader accepts a quoted `vehicles.start_time` (a string instead of a YAML timestamp)
- fixed: the map loading works with pandas 3 (`delim_whitespace` was removed)
- changed: the request location sampling (`generate_demand_positions`) computes the candidate nodes once per zone (procedures `create_zone_sampling_nodes` and `add_neighborhood_zone_sampling_nodes`, replacing the function `sample_demand_positions_with_neighborhood`) and picks a random one per request, instead of intersecting the zone with the road edges for every request; the temporary table `selected_demand_in_area` holds ids only. Millions of requests are sampled in minutes, without gigabytes of temporary data; the sampling distribution is unchanged
- added: demand area generation step (`demand_area_generation` config section): the area is created from the demand as the buffered convex hull of the zones with demand (SQL function `get_area_for_demand`) and inserted into `areas` before the Road Graph Tool pipeline, so the road network also covers the roads around the demand
- fixed: SQL function `get_area_for_demand`: the zone type filter was ignored when a center point was given; the origin and destination counts of a zone were merged instead of summed when they were equal; more than one dataset failed; no zone with enough requests is an error instead of a NULL area
- added: speed calibration step (`speed_calibration` config section, SQL functions `compute_speed_factor` and `select_zone_representative_nodes`): one speed factor per area, computed in the database as the ratio of the network travel times between the zones of the recorded trips to their recorded durations; the result is the value for the Road Graph Tool `dm_generator.speed_factor`
- added: the online mode of an instance (`online_mode` config section: `on`, `batch_period`, `allow_delay_promised_pickup`): the requests are known from their time on and planned in batches; a pickup time promised in a batch is never delayed unless allowed; solvers must support the online mode explicitly (`DARPInstanceConfiguration.online_mode`, parsed and validated by `load_online_mode`)
- added: the minimum plan revenue (`min_plan_revenue` with the revenue per served request `request_revenue` in the instance config): every non-empty plan must earn at least the minimum; solvers must support it explicitly, and the solution checker reports a violation as `MIN_PLAN_REVENUE`
- changed: in the fleet-sizing mode, the solution checker also checks the max route duration (from the plan departure at the first pickup) and the capacity, using `vehicles.capacity` of the instance config for the vehicles generated by the solver (previously a placeholder capacity of 999 and no route duration limit)
- added: the solution checker verifies the plan arrival time against the recomputed end of the plan (`PLAN_ARRIVAL_TIME_MISMATCH`); previously a misreported plan end went unnoticed, and with it the plan duration
- added: separate pickup and drop-off service times (`pickup_service_time`, `dropoff_service_time` request columns, falling back to the request's `service_time`) and an instance-wide default `service_time` in the instance config
- added: a non-zero `cost.distance_weight` without `dist_filepath` is rejected on instance load; the README documents the generation of the distance matrix by Road Graph Tool (`dm_generator.distance_matrix`)
- added: the graph editor is hosted at <https://fido.ninja/darp-instances-editor/> (deployed by the `deploy-gui` GitHub workflow over FTP) and the headless instance builder runs as an HTTP service (`web/graph-editor/server`, `POST /instances`, containerized by the root `Dockerfile` for Google Cloud Run); the CLI gained `--service <url>` to build through it without a local browser
- added: headless instance builder (`web/graph-editor/tools/build-instance.ts`, `npm run build-instance`): validates an instance spec (`JSON/instance_spec.schema.json`, a road graph with travel times, vehicles and requests), derives the distance matrix with the graph editor code, writes the instance files and renders `instance.png` through the editor in headless Chromium; a JSON summary with errors or warnings is printed for automation (e.g., LLM-generated test instances)
- changed (breaking, unreleased format only): seating unified on the slot-type model — vehicles declare alternative seating `configurations` (slot type → count mappings over `standard`, `wheelchair`, `electric_wheelchair`, `stroller`; `capacity` remains as sugar for one all-standard layout), passengers are per-slot-type counts (`passengers_*` request columns, previously `demand_*`), and the onboard load must fit at least one configuration at every stop (the fitting layout may change mid-operation — configurations model shared physical spots). The recently added `wheelchair_slots` vehicle field is removed (use a configuration); `WHEELCHAIR_CAPACITY` verdicts are now reported as `CAPACITY`; `child_seats` stays a separate equipment count. Legacy `Slot_Type` request columns and `slots`/enum-keyed `configurations` vehicle fields are translated on load.
- changed: `Demand` class renamed to `Passengers` (defaults to one standard passenger); per-request hard constraints (`required_vehicle_id`, `exclusive`, `required_equipment`) moved from `Request` into `RequestConstraints`; the legacy integer equipment mechanism and `EquipmentType` enum are removed

- added: unified extended instance format (all fields optional, legacy instances unchanged): `max_delay` (canonical name of `max_travel_time_delay`), boarding-anchored `max_travel_delay` (absolute/relative), per-request constraint override columns (inherit / override / disabled), composite demand (seats, wheelchair slots, child seats), named vehicle equipment, exclusive rides, per-request service times, required arrival times with a symmetric earliness bound, walking distance limits, per-vehicle driver rules (total/continuous drive time, minimum pause) and operation windows checked per stop, per-vehicle `return_to_depot`, and a distance matrix (`dist_filepath`) — documented in the README per-file reference sections (instance config, requests, vehicles)
- added: generalized weighted cost model (`cost` config section) whose defaults reproduce the legacy cost exactly
- changed (breaking, unreleased format only): `cost` of solutions and plans is a number (real) in the JSON schema, not an integer in seconds; `cost_minutes` stays an integer
- added: optional `cost_components` breakdown (component key → weighted contribution) in solution and plan files (`JSON/cost_components.schema.json`), validated by the solution checker (`PLAN_COST_COMPONENT` / `SOLUTION_COST_COMPONENT`)
- changed: the cost components are defined once in the registry `darpinstances.cost_model` (config keys, defaults, legacy fallbacks, checker accumulation, schema tests); unknown keys in the `cost` config section are rejected
- added: the solution checker verdict reports the computed cost and its per-component breakdown, and cost mismatch messages include the breakdown
- fixed: `vehicle_capital_cost` is charged per non-empty plan (like `fixed_plan_cost`), as documented; previously the checker charged it to every listed plan, including empty ones, so the cost depended on whether a solver lists unused vehicles
- added: solution checker validates all new constraints and reports failures per constraint class in the JSON verdict
- changed (breaking interpretation): the derived maximum drop-off time no longer includes the `max_pickup_delay` slack — a late pickup now eats into the delay budget (the window equals `desired pickup + min travel time + max_delay` exactly); re-checking pre-existing solutions may flag drop-offs that used the old slack
- fixed: the instance loader resolves the distance matrix of instances that specify `area_dir` without `dm_filepath` again (`<area_dir>/dm.h5`, then `<area_dir>/dm.csv`, as the C++ reader does); previously loading such instances failed with `config must specify export.dir` (#15)
- fixed: vehicles.json operation windows are timezone-aware and accept plain seconds; vehicles.json can specify `position` directly without a stations file

- fixed: solution checker no longer adds `max_pickup_delay` to action max times a second time (it is already included on instance load)
- changed: solution checker now requires reported arrival times to exactly match the schedule recomputed from the travel time matrix (previously a warning with 1 s tolerance)
- fixed: `max_ride_time`, `max_route_duration`, and `return_to_depot` are now loaded from the instance config (previously hard-coded to disabled for YAML instances)
- fixed: solution loader reads dropped requests via the schema key `index` (`id` kept as fallback) and action service time via the schema key `service_duration` (`service_time` kept as fallback)
- added: solution checker CLI exits with code 1 on failure, prints a machine-readable JSON verdict, and supports `--report <file>` and `--max-errors <n>`
- added: pytest suite for the solution checker (`python/tests`)

## v1.1.2

### Code

- added: results filtering based on path regex
- updated: Solution checker update that discovered small inaccuracies in the VGA results
- updated: README updates, ITSC conference presentation slides added

### Dataset

- fixed: Fixed small inaccuracies in the results of the VGA method in selected instances

## v1.1.1

### Dataset

- updated: improved sizing of the NYC 16 hour instance by 4 vehicles
- fixed and added: the results of the insertion heuristic are now available for all 16 hour instances. The previously existing results now use the correct number of vehicles from sizing. 

## v1.1.0

### Code

- fixed: typos, graphics and quality of life improvements
- fixed: vehicle generation now returns the requested number of vehicles and not less
- changed: improved initial vehicle location sampling in instances with long duration (e.g., 16 hours)

### Dataset

- fixed: moved the 16-hour instances to start at 7:00 instead of 18:00, as they were intended to be.
- changed: using the updated sampling of initial vehicle locations in all 16-hour instances.
- changed: the archive structure on Zenodo is now more convenient for selective downloads.

## v1.0.0

Initial public release.