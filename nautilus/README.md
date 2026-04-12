# AMC Nautilus Extension

This directory contains a GNOME Nautilus (Files) extension prototype.

## Language choice

Nautilus context-menu extensions are commonly built with:

- Python (`python3-nautilus`)
- C (`libnautilus-extension`)

JavaScript is the standard for GNOME Shell extensions, not Nautilus menu providers.

## What this extension does

`amc_extension.py` adds:

- `AMC open` for selected local paths (files or directories), plus folder background:
  - runs `amc open <path...>`
  - for `.amc` containers, `amc open` resolves and opens the container main target
  - if `main:: .` is set in `#amc.st`, `amc open` opens the `.amc` directory itself
  - for `.amcl.st` files, `amc open` reads `KEY:: ./path` entries relative to the list file, or `KEY:: /absolute/path` entries, and opens each listed target

- `AMC containerize` for selected files (1..n):
  - shown only when every selected item is a regular file
  - not shown for directory selections (including `.amc` containers)
  - runs `amc containerize --commit <selected-paths...>`

- `AMC rename` for selected local items:
  - opens a dialog with `Cancel`, `New name / replacement`, and `Regex mode`
  - non-regex mode renames exactly one selected item to the new name
  - regex mode applies `match regex -> replacement` on each selected basename
  - files and `.amc` containers use `amc rename`; non-container directories are renamed directly

- `AMC open-metadata-editor` when selection/background is a `.amc` container or inside one:
  - runs `amc open-metadata-editor <path>`
  - `amc open-metadata-editor` resolves the enclosing `.amc` container
  - launches the configured metadata editor binary with the container path as single argument

`amc_accels.py` maps shortcuts for AMC actions:

- `Ctrl+Alt+O` -> `AMC open`
- `Ctrl+Alt+M` -> `AMC open-metadata-editor`

## Metadata editor config

Create `~/.config/amc/config.json` with a `metadata-editor` field.
Use only the editor binary name/path (no extra arguments).

```json
{
  "metadata-editor": "my-metadata-editor"
}
```

## Local install for development

1. Install Nautilus Python bindings (package name varies by distro, usually `python3-nautilus`).
   Also install `zenity` for the rename input dialog.
2. Create extensions directory if needed:

```bash
mkdir -p ~/.local/share/nautilus-python/extensions
```

3. Symlink extension entrypoint:

```bash
ln -sf "$(pwd)/nautilus/amc_extension.py" ~/.local/share/nautilus-python/extensions/amc_extension.py
```

`amc_extension.py` is the single Nautilus entry point. It loads `amc_accels.py` internally from the repository path (via the entrypoint file's real path), so a second symlink is not required.

If you previously symlinked `amc_accels.py` directly, remove it to avoid duplicate accelerator registration:

```bash
rm -f ~/.local/share/nautilus-python/extensions/amc_accels.py
```

4. Restart Nautilus:

```bash
nautilus -q
```

Then open Nautilus and use right-click menus or the configured keyboard shortcuts.

## Debugging tips

- Launch Nautilus from a terminal to observe extension print output.
- After edits, run `nautilus -q` and reopen Nautilus.
- Verify accelerator wiring logs by launching Nautilus from terminal and checking for `AMC accels configured:`.
- If shortcuts still do not trigger, run `nautilus -q` again after focusing a file view and retry.
