"""
Installation of the SQL of the Ridesharing DARP Instances (tables, functions and procedures for the demand, zones
and trips) into a database. The script ``python/scripts/install_sql.py`` is the command line interface of this
module.
"""
import logging
from collections.abc import Iterator
from pathlib import Path

from roadgraphtool.sql_install import install_sql as install_rgt_sql

# The SQL directory is in the root of the repository, not in the package, so the package has to be installed from a
# checkout of the repository as an editable install.
DEFAULT_SQL_DIR = Path(__file__).resolve().parents[2] / "SQL"


def iter_sql_files(sql_dir: Path) -> Iterator[Path]:
    """The SQL files in the order they have to be executed: tables, functions, procedures."""
    yield from sorted((sql_dir / "tables").glob("*.sql"))
    yield from sorted((sql_dir / "functions").rglob("*.sql"))
    yield from sorted((sql_dir / "procedures").rglob("*.sql"))


def install_sql(*, config, db, sql_dir: Path | None = None, include_rgt: bool = True) -> None:
    """
    Installs the SQL of the Ridesharing DARP Instances into the configured database. The SQL of Road Graph Tool, which
    it builds on, is installed first.

    :param config: parsed Road Graph Tool config (``roadgraphtool.config.parse_config_file``); its ``schema`` is the
        target schema (``public`` if it is not set)
    :param db: initialized Road Graph Tool database (``roadgraphtool.db.db`` after ``roadgraphtool.db.init_db``)
    :param sql_dir: directory with the SQL files, the ``SQL`` directory of the repository by default
    :param include_rgt: install the SQL of Road Graph Tool first; turn off only if it is already installed
    """
    if sql_dir is None:
        sql_dir = DEFAULT_SQL_DIR
    if not sql_dir.is_dir():
        raise FileNotFoundError(f"SQL directory not found at '{sql_dir}'.")

    if include_rgt:
        install_rgt_sql(config=config, db=db, include_tests=True)

    schema = getattr(config, "schema", "public")
    logging.info("Installing the Ridesharing DARP Instances SQL from %s", sql_dir)
    for sql_file in iter_sql_files(sql_dir):
        logging.info("Executing %s", sql_file.relative_to(sql_dir))
        db.execute_script(sql_file, schema=schema)
    logging.info("Done.")
