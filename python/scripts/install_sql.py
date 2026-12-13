"""Installs the SQL of Road Graph Tool and of the Ridesharing DARP Instances into the database of a Road Graph Tool
config. Command line interface of ``darpinstances.sql_install.install_sql``.

Usage:
    python install_sql.py <path to the Road Graph Tool YAML config file>
"""
import logging
import sys
from pathlib import Path

from roadgraphtool.config import parse_config_file, set_logging
from roadgraphtool.db import db, init_db

from darpinstances.sql_install import install_sql


def main() -> int:
    args = sys.argv
    if len(args) < 2:
        logging.error("You have to provide a path to the road-graph-tool YAML config file as an argument.")
        return -1

    config = parse_config_file(Path(args[1]))
    init_db(config)
    set_logging(config)
    install_sql(config=config, db=db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
