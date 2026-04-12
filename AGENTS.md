# AGENTS Guide for k4

This file is for coding agents working in this repository.

## Project overview

- `k4` is a small Python CLI for local workstation tasks.
- The current commands focus on writing bootable image files to block devices and batch-converting image or video files.
- The project shells out to system tools such as `dd`, `pv`, `magick`, and `ffmpeg`, with lightweight helpers in `k4/util.py`.

## Repo layout

- `k4/__main__.py`: CLI entrypoint and argparse wiring.
- `k4/local/image.py`: image-writing subcommands such as `image to-blockdev`.
- `k4/local/convert.py`: batch conversion logic for image and video files.
- `k4/util.py`: shell-command helpers, path helpers, and logging utilities.
- `README.md`: currently minimal; do not assume it is complete documentation.

## Setup and local validation

- Install deps: `poetry install`
- Run tests: `poetry run pytest`
- Run CLI entrypoint: `poetry run python -m k4 --help`
- Check `kpyutils` linkage when relevant: `poetry run python -c "import kpyutils; print(kpyutils.__file__)"`

## Coding conventions used here

- Use 2-space indentation in Python files (see `.pylintrc`).
- Prefer existing patterns over refactors; keep this repo lightweight.
- Keep functions and variables `snake_case`.
- Avoid adding broad architectural abstractions unless they remove concrete duplication already present.
- Prefer direct helpers and straightforward subprocess-based code over framework-like structure.

## Safety and behavior constraints

- Do not run destructive device-writing commands on a real host unless the user explicitly wants that.
- Be careful with commands that touch block devices or delete originals after conversion.
- Favor validating command construction and CLI behavior over executing risky system operations.

## When making changes

- Limit edits to the smallest coherent unit.
- If CLI behavior changes, update argparse wiring in `k4/__main__.py` and the relevant module under `k4/local/`.
- Keep shell command assembly readable; subtle quoting mistakes can break core functionality.
- If adding new command modules, follow the existing `add_command(subparsers)` pattern.

## Tooling rules

- Do not use `ls`; use the `Read` tool to inspect directories instead.
- Do not use `truncate`; use the `Write` tool instead.

## Known practical notes

- Development commonly depends on a local path dependency `../kpyutils` from `pyproject.toml`.
- The Poetry project name is currently `k44net`, but the import/package directory is `k4`.
- The workspace may also include neighboring local projects such as `../kpyutils` and `../zmirror`.
- The repository may contain generated/temp artifacts (`temp/`, `__pycache__/`, etc.); avoid relying on them.
