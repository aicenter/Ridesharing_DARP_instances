"""
Tests of the HDF format of solutions and plan lists (darpinstances.solution_hdf).

The files in fixtures/hdf were written by DARP-Benchmark: each HDF file and the JSON file of the same name come from
two runs of the same experiment that differ only in the output format, so they hold the same data.
"""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

import darpinstances.results
import darpinstances.solution
import darpinstances.solution_checker
from darpinstances.solution_checker import SolutionChecker
from darpinstances.solution_hdf import (
    is_hdf_path,
    load_plans_data,
    load_plans_hdf,
    load_solution_data,
    load_solution_hdf,
    load_solution_tables,
    save_plans_hdf,
    save_solution_hdf,
)

FIXTURE_DIR = Path(__file__).parent / "fixtures"
HDF_FIXTURE_DIR = FIXTURE_DIR / "hdf"
SCRIPT_PATH = Path(__file__).parent.parent / "scripts" / "convert_solution_format.py"


def load_json_fixture(name: str):
    return json.loads((HDF_FIXTURE_DIR / name).read_text(encoding="utf-8"))


def action(action_id: int, request_index: int, action_type: str, node: int, min_time: int, max_time: int) -> dict:
    return {
        "id": action_id, "request_index": request_index, "type": action_type, "position": {"index": node},
        "min_time": min_time, "max_time": max_time, "service_duration": 0,
    }


def basic_solution() -> dict:
    """A complete, correct solution of the basic fixture instance: one vehicle serves both requests."""
    vehicle = {"index": 0, "capacity": 4, "initial_location": 0}
    cost_components = {"travel_time": 420.0, "passenger_delay": 0.0, "vehicle_capital": 0.0, "plan_duration": 0.0}
    return {
        "feasible": True,
        "cost": 420.0,
        "cost_components": dict(cost_components),
        "cost_minutes": 7,
        "total_passenger_delay": 0,
        "total_passenger_ride_time": 420,
        "total_driving_time": 420,
        "plan_count": 1,
        "plans": [
            {
                "cost": 420.0,
                "cost_components": dict(cost_components),
                "vehicle": dict(vehicle),
                "departure_time": 900,
                "arrival_time": 1360,
                "actions": [
                    {"arrival_time": 1000, "departure_time": 1000, "action": action(0, 0, "pickup", 1, 1000, 1120)},
                    {"arrival_time": 1060, "departure_time": 1100, "action": action(2, 1, "pickup", 3, 1100, 1220)},
                    {"arrival_time": 1160, "departure_time": 1160, "action": action(3, 1, "drop_off", 1, 1160, 1460)},
                    {"arrival_time": 1360, "departure_time": 1360, "action": action(1, 0, "drop_off", 2, 1200, 1500)},
                ],
            }
        ],
        "dropped_requests": [],
    }


def solution_with_dropped_request() -> dict:
    """The basic solution without request 1, which is dropped."""
    solution = basic_solution()
    plan = solution["plans"][0]
    plan["actions"] = [
        {"arrival_time": 1000, "departure_time": 1000, "action": action(0, 0, "pickup", 1, 1000, 1120)},
        {"arrival_time": 1200, "departure_time": 1200, "action": action(1, 0, "drop_off", 2, 1200, 1500)},
    ]
    plan["arrival_time"] = 1200
    for target in (solution, plan):
        target["cost"] = 300.0
        target["cost_components"]["travel_time"] = 300.0
    solution["cost_minutes"] = 5
    solution["total_passenger_ride_time"] = 200
    solution["total_driving_time"] = 300
    solution["dropped_requests"] = [
        {
            "index": 1,
            "pickup": action(2, 1, "pickup", 3, 1100, 1220),
            "drop_off": action(3, 1, "drop_off", 1, 1160, 1460),
            "min_travel_time": 60,
        }
    ]
    return solution


def check(solution_path: Path, config_name: str = "config.yaml"):
    instance, _, time_loader = darpinstances.solution_checker.load_instance(FIXTURE_DIR / "basic" / config_name)
    solution = darpinstances.solution.load_solution(solution_path, instance, time_loader)
    return SolutionChecker().check_solution(instance, solution)


def test_hdf_extensions():
    assert is_hdf_path("solution.h5")
    assert is_hdf_path(Path("dir") / "solution.hdf5")
    assert is_hdf_path("solution.hdf")
    assert not is_hdf_path("config.yaml-solution.json")


@pytest.mark.parametrize("name", ["solution", "solution_fleet_sizing"])
def test_solution_written_by_benchmark_equals_its_json(name):
    """The HDF solution of DARP-Benchmark is loaded as the dictionary of its JSON solution, keys in the same order."""
    hdf_solution = load_solution_hdf(HDF_FIXTURE_DIR / f"{name}.h5")
    json_solution = load_json_fixture(f"{name}.json")

    assert hdf_solution == json_solution
    assert list(hdf_solution) == list(json_solution)
    assert list(hdf_solution["plans"][0]) == list(json_solution["plans"][0])


def test_fleet_sizing_fixture_has_virtual_vehicle():
    """Guards the fixture: the fleet-sizing case must cover the virtual vehicle and the problem field."""
    solution = load_solution_hdf(HDF_FIXTURE_DIR / "solution_fleet_sizing.h5")

    assert solution["problem"] == "fleet-sizing"
    assert solution["virtual_vehicle"]["type"] == "virtual"
    assert solution["plans"][0]["vehicle"] == solution["virtual_vehicle"]


def test_plan_list_written_by_benchmark_equals_its_json():
    assert load_plans_hdf(HDF_FIXTURE_DIR / "pooling_plans.h5") == load_json_fixture("pooling_plans.json")


@pytest.mark.parametrize("name", ["solution", "solution_fleet_sizing"])
def test_save_and_load_gives_the_same_solution(name, tmp_path):
    solution = load_json_fixture(f"{name}.json")
    path = tmp_path / "solution.h5"

    save_solution_hdf(solution, path)

    assert load_solution_hdf(path) == solution
    assert load_solution_data(path) == solution


def test_save_and_load_keeps_dropped_requests(tmp_path):
    solution = solution_with_dropped_request()
    path = tmp_path / "solution.h5"

    save_solution_hdf(solution, path)

    assert load_solution_hdf(path) == solution


def test_save_and_load_of_infeasible_solution(tmp_path):
    path = tmp_path / "solution.h5"

    save_solution_hdf({"feasible": False}, path)

    assert load_solution_hdf(path) == {"feasible": False}


def test_save_and_load_of_solution_without_plans(tmp_path):
    solution = basic_solution()
    solution["plans"] = []
    solution["plan_count"] = 0
    path = tmp_path / "solution.h5"

    save_solution_hdf(solution, path)

    assert load_solution_hdf(path) == solution


def test_save_and_load_gives_the_same_plan_list(tmp_path):
    plans = load_json_fixture("pooling_plans.json")
    path = tmp_path / "pooling_plans.h5"

    save_plans_hdf(plans, path)

    assert load_plans_hdf(path) == plans
    assert load_plans_data(path) == plans


def test_position_without_node_index_is_refused(tmp_path):
    solution = basic_solution()
    solution["plans"][0]["actions"][0]["action"]["position"] = {"x": 1.5, "y": 2.5}

    with pytest.raises(ValueError, match="node indices"):
        save_solution_hdf(solution, tmp_path / "solution.h5")


def test_plans_with_different_cost_components_are_refused(tmp_path):
    solution = basic_solution()
    second_plan = copy.deepcopy(solution["plans"][0])
    del second_plan["cost_components"]["plan_duration"]
    solution["plans"].append(second_plan)

    with pytest.raises(ValueError, match="cost components"):
        save_solution_hdf(solution, tmp_path / "solution.h5")


def solution_with_movement_actions() -> dict:
    """The basic solution with a reroute and a wait in front of its actions and the totals of the format version 2.
    The times are not a correct schedule; only the storage is tested."""
    solution = basic_solution()
    solution["total_waiting_time"] = 70
    solution["total_service_time"] = 0
    solution["plans"][0]["actions"][:0] = [
        {"arrival_time": 950, "departure_time": 950, "action": {"id": 4, "type": "reroute", "position": {"index": 3}}},
        {"arrival_time": 950, "departure_time": 980, "action": {"id": 5, "type": "wait", "position": {"index": 3}}},
    ]
    return solution


def test_save_and_load_keeps_actions_without_request(tmp_path):
    solution = solution_with_movement_actions()
    path = tmp_path / "solution.h5"
    save_solution_hdf(solution, path)
    assert load_solution_hdf(path) == solution

    _, _, actions = load_solution_tables(path)
    assert actions["type"].astype(str).tolist()[:3] == ["reroute", "wait", "pickup"]
    assert actions["request_index"].tolist()[:3] == [-1, -1, 0]


def test_format_version_1_is_still_read(tmp_path):
    import h5py
    path = tmp_path / "solution.h5"
    save_solution_hdf(basic_solution(), path)
    with h5py.File(path, "r+") as file:
        file.attrs["format_version"] = 1
    assert load_solution_hdf(path) == basic_solution()


def test_unknown_format_version_is_refused(tmp_path):
    import h5py
    path = tmp_path / "solution.h5"
    save_solution_hdf(basic_solution(), path)
    with h5py.File(path, "r+") as file:
        file.attrs["format_version"] = 3

    with pytest.raises(ValueError, match="format version"):
        load_solution_hdf(path)


@pytest.mark.parametrize("solution_factory", [basic_solution, solution_with_dropped_request])
def test_checker_gives_the_same_result_for_both_formats(solution_factory, tmp_path):
    solution = solution_factory()
    json_path = tmp_path / "solution.json"
    json_path.write_text(json.dumps(solution), encoding="utf-8")
    hdf_path = tmp_path / "solution.h5"
    save_solution_hdf(solution, hdf_path)

    json_ok, json_failures = check(json_path)
    hdf_ok, hdf_failures = check(hdf_path)

    assert json_ok, json_failures
    assert hdf_ok, hdf_failures


def test_checker_finds_the_same_failure_in_both_formats(tmp_path):
    """A wrong arrival time is reported for the HDF solution as for the JSON one."""
    solution = basic_solution()
    solution["plans"][0]["actions"][3]["arrival_time"] = 1300
    solution["plans"][0]["actions"][3]["departure_time"] = 1300
    json_path = tmp_path / "solution.json"
    json_path.write_text(json.dumps(solution), encoding="utf-8")
    hdf_path = tmp_path / "solution.h5"
    save_solution_hdf(solution, hdf_path)

    json_ok, json_failures = check(json_path)
    hdf_ok, hdf_failures = check(hdf_path)

    assert not json_ok
    assert not hdf_ok
    assert hdf_failures == json_failures


def test_solution_tables():
    json_solution = load_json_fixture("solution.json")

    attributes, plans, actions = load_solution_tables(HDF_FIXTURE_DIR / "solution.h5")

    assert attributes["feasible"] is True
    assert attributes["cost"] == json_solution["cost"]
    assert attributes["plan_count"] == len(json_solution["plans"])
    assert len(plans) == len(json_solution["plans"])
    assert plans["cost"].tolist() == [plan["cost"] for plan in json_solution["plans"]]
    assert plans["action_count"].tolist() == [len(plan["actions"]) for plan in json_solution["plans"]]
    assert "cost_component_travel_time" in plans.columns

    json_actions = [
        (plan_index, action_data) for plan_index, plan in enumerate(json_solution["plans"])
        for action_data in plan["actions"]
    ]
    assert actions["plan"].tolist() == [plan_index for plan_index, _ in json_actions]
    assert actions["type"].astype(str).tolist() == [data["action"]["type"] for _, data in json_actions]
    assert actions["arrival_time"].tolist() == [data["arrival_time"] for _, data in json_actions]
    assert actions["request_index"].tolist() == [data["action"]["request_index"] for _, data in json_actions]
    assert actions["position"].tolist() == [data["action"]["position"]["index"] for _, data in json_actions]


def test_results_loader_reads_hdf_solution(tmp_path):
    solution = basic_solution()
    save_solution_hdf(solution, tmp_path / "config.yaml-solution.h5")
    (tmp_path / "config.yaml-performance.json").write_text(json.dumps({"total_time": 1}), encoding="utf-8")

    loaded_solution, performance = darpinstances.results.load_results_from_folder(str(tmp_path))

    assert performance == {"total_time": 1}
    assert loaded_solution.pop("used_connections") == -1
    assert loaded_solution == solution


@pytest.fixture
def converter():
    spec = importlib.util.spec_from_file_location("convert_solution_format", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_converter_converts_a_directory_tree_both_ways(converter, tmp_path):
    experiment_dir = tmp_path / "area" / "experiment"
    experiment_dir.mkdir(parents=True)
    solution = load_json_fixture("solution_fleet_sizing.json")
    plans = load_json_fixture("pooling_plans.json")
    (experiment_dir / "config.yaml-solution.json").write_text(json.dumps(solution), encoding="utf-8")
    (experiment_dir / "pooling_plans.json").write_text(json.dumps(plans), encoding="utf-8")
    # not a solution: must stay untouched
    (experiment_dir / "config.yaml-performance.json").write_text("{}", encoding="utf-8")

    sources = converter.find_sources(tmp_path, "hdf")
    assert [source.name for source in sources] == ["config.yaml-solution.json", "pooling_plans.json"]
    for source in sources:
        converter.convert(source, "hdf", remove_source=True)

    assert sorted(path.name for path in experiment_dir.iterdir()) == [
        "config.yaml-performance.json", "config.yaml-solution.h5", "pooling_plans.h5"
    ]
    assert load_solution_hdf(experiment_dir / "config.yaml-solution.h5") == solution
    assert load_plans_hdf(experiment_dir / "pooling_plans.h5") == plans

    sources = converter.find_sources(tmp_path, "json")
    assert [source.name for source in sources] == ["config.yaml-solution.h5", "pooling_plans.h5"]
    for source in sources:
        converter.convert(source, "json", remove_source=False)

    assert json.loads((experiment_dir / "config.yaml-solution.json").read_text(encoding="utf-8")) == solution
    assert json.loads((experiment_dir / "pooling_plans.json").read_text(encoding="utf-8")) == plans
    assert (experiment_dir / "config.yaml-solution.h5").exists(), "The source is kept unless its removal is asked for"


def test_converter_refuses_a_file_already_in_the_target_format(converter):
    with pytest.raises(ValueError, match="already"):
        converter.convert(HDF_FIXTURE_DIR / "solution.h5", "hdf", remove_source=False)
