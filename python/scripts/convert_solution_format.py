"""
Converts solution files and plan lists between the JSON and the HDF format.

The HDF format holds the same data in tables and is tens of times smaller for large solutions; the JSON format can be
read in a text editor. Every converted file is read back and compared with its source.

Examples:
    # all solutions and plan lists below a directory to HDF, removing the JSON files
    python convert_solution_format.py results/ --to hdf --remove-source

    # one HDF solution to JSON, to look into it
    python convert_solution_format.py config.yaml-solution.h5 --to json
"""
import argparse
import json
import logging
from pathlib import Path
from typing import List

from darpinstances.solution_hdf import (
    is_hdf_path,
    load_plans_data,
    load_solution_data,
    save_plans_hdf,
    save_solution_hdf,
)

#: names of the plan list files written by the solvers (without the extension)
PLAN_LIST_NAMES = ("pooling_plans", "vga_plans")

EXTENSIONS = {"json": ".json", "hdf": ".h5"}


def is_solution(path: Path) -> bool:
    return path.stem.endswith("-solution") or "-solution-" in path.stem


def is_plan_list(path: Path) -> bool:
    return path.stem in PLAN_LIST_NAMES


def find_sources(root: Path, target_format: str) -> List[Path]:
    """The solutions and plan lists below root in the other format than target_format."""
    source_is_hdf = target_format == "json"
    return sorted(
        path for path in root.rglob("*")
        if path.is_file()
        and (is_hdf_path(path) if source_is_hdf else path.suffix == ".json")
        and (is_solution(path) or is_plan_list(path))
    )


def convert(source: Path, target_format: str, remove_source: bool) -> Path:
    """
    Converts one file to the target format, next to the source.

    :return: the path of the converted file
    """
    source_is_hdf = is_hdf_path(source)
    if source_is_hdf == (target_format == "hdf"):
        raise ValueError(f"{source} is already in the {target_format} format")
    target = source.with_suffix(EXTENSIONS[target_format])

    # a plan list is a JSON array of plans; an HDF file is a solution when it has the feasible attribute
    if source_is_hdf:
        import h5py
        with h5py.File(source, "r") as file:
            plan_list = "feasible" not in file.attrs
    else:
        plan_list = None

    if plan_list is None:
        data = load_solution_data(source)
        plan_list = isinstance(data, list)
    else:
        data = load_plans_data(source) if plan_list else load_solution_data(source)

    if target_format == "hdf":
        if plan_list:
            save_plans_hdf(data, target)
        else:
            save_solution_hdf(data, target)
    else:
        with open(target, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

    converted = load_plans_data(target) if plan_list else load_solution_data(target)
    if converted != data:
        target.unlink()
        raise RuntimeError(f"The converted file does not hold the data of {source}; the source is kept")

    if remove_source:
        source.unlink()
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "paths", type=Path, nargs="+",
        help="Files to convert, or directories: in a directory tree, the solutions (*-solution.*) and the plan lists "
             "(pooling_plans.*, vga_plans.*) in the other format are converted")
    parser.add_argument("--to", choices=sorted(EXTENSIONS), required=True, help="Target format")
    parser.add_argument(
        "--remove-source", action="store_true", help="Delete each source file after its conversion was verified")
    args = parser.parse_args()

    logging.getLogger().setLevel(logging.WARNING)

    sources = []
    for path in args.paths:
        if path.is_dir():
            sources.extend(find_sources(path, args.to))
        elif path.is_file():
            sources.append(path)
        else:
            parser.error(f"{path} does not exist")

    source_size = 0
    target_size = 0
    for index, source in enumerate(sources, start=1):
        size = source.stat().st_size
        target = convert(source, args.to, args.remove_source)
        source_size += size
        target_size += target.stat().st_size
        print(f"[{index}/{len(sources)}] {source} -> {target.name} "
              f"({size / 1e6:.1f} MB -> {target.stat().st_size / 1e6:.1f} MB)")
    print(f"{len(sources)} files converted, {source_size / 1e6:.1f} MB -> {target_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
