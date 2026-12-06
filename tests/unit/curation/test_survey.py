import textwrap
from pathlib import Path

import pytest

from orderwitness.curation.survey import survey


def write(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text))
    return root


SETUP_PY = """
    from setuptools import setup, find_packages
    import os

    setup(
        name="demo",
        python_requires=">=3.6",
        install_requires=["requests>=2.0", "six"],
        tests_require=["pytest==5.2.1"],
        extras_require={"test": ["mock"], "docs": ["sphinx"]},
        classifiers=[
            "Programming Language :: Python :: 3.6",
            "Programming Language :: Python :: 3.7",
            "License :: OSI Approved :: MIT License",
        ],
        version=os.environ.get("NEVER_EVALUATED", "0"),
    )
"""


def test_setup_py_is_read_without_running_it(tmp_path: Path) -> None:
    result = survey(write(tmp_path, {"setup.py": SETUP_PY}))
    assert result.python_requires == (">=3.6",)
    assert result.classifier_versions == ("3.6", "3.7")
    assert result.install_requires == ("requests>=2.0", "six")
    assert result.test_requires == ("pytest==5.2.1", "mock")


def test_setup_cfg_pyproject_tox_and_ci_versions(tmp_path: Path) -> None:
    root = write(
        tmp_path,
        {
            "setup.cfg": """
                [metadata]
                classifiers =
                    Programming Language :: Python :: 3.8
                [options]
                python_requires = >=3.7
                install_requires =
                    attrs
                [options.extras_require]
                testing = pytest-cov
                [tool:pytest]
                testpaths = tests
            """,
            "pyproject.toml": '[project]\nrequires-python = ">=3.7"\ndependencies = ["click"]\n',
            "tox.ini": "[tox]\nenvlist = py27, py36, py37-django\n[pytest]\naddopts = -q\n",
            ".travis.yml": 'language: python\npython:\n  - "2.7"\n  - "3.6"\n  - 3.7\n',
            ".github/workflows/ci.yml": (
                "jobs:\n  t:\n    strategy:\n      matrix:\n        python-version: [3.8, '3.9']\n"
            ),
        },
    )
    result = survey(root)
    assert result.python_requires == (">=3.7",)
    assert result.classifier_versions == ("3.8",)
    assert result.install_requires == ("attrs", "click")
    assert result.test_requires == ("pytest-cov",)
    assert result.tox_versions == ("2.7", "3.6", "3.7")
    assert result.ci_versions == ("2.7", "3.6", "3.7", "3.8", "3.9")
    assert result.pytest_config == ("tox.ini", "setup.cfg")


def test_requirement_files_pins_layout_and_python2_sources(tmp_path: Path) -> None:
    root = write(
        tmp_path,
        {
            "requirements.txt": "requests\n",
            "requirements-dev.txt": "pytest==4.6.11  # pinned\nflake8\n",
            "src/demo/__init__.py": "",
            "tests/conftest.py": "",
            "tests/test_old.py": "print 'hello'\n",
            ".tox/py27/lib/ignored.py": "print 'not counted'\n",
        },
    )
    result = survey(root)
    assert result.requirement_files == ("requirements-dev.txt", "requirements.txt")
    assert result.pytest_pins == ("requirements-dev.txt: pytest==4.6.11",)
    assert result.src_layout is True
    assert result.pytest_config == ("conftest.py",)
    assert result.python_files == 3
    assert result.unparseable_files == ("tests/test_old.py",)


def test_broken_or_missing_files_give_an_empty_survey(tmp_path: Path) -> None:
    root = write(tmp_path, {"setup.py": "setup(\n", "setup.cfg": "not ini [", "tox.ini": "[[["})
    result = survey(root)
    assert result.python_requires == ()
    assert result.install_requires == ()
    assert result.unparseable_files == ("setup.py",)


def test_a_missing_root_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        survey(tmp_path / "absent")
