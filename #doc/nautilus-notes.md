# Nautilus Notes

These are findings from debugging the AMC Nautilus extension.

## External AMC Process

- Launching `amc` from the Nautilus extension works better when the process is spawned immediately in the Nautilus callback, and only the wait/logging is moved to a worker thread.
- Spawning `amc` from inside a newly created worker thread showed delayed behavior: `AMC worker exec` was logged, but the actual process launch/effects often did not happen until a later Nautilus interaction.
- Bypassing `/usr/local/bin/amc` and launching `/#/sysprojects/amc/.venv/bin/python -m amc ...` directly from the extension was more reliable.

## Observed Nautilus Behavior

- With the delayed-spawn implementation, Nautilus interactions such as another right click or a refresh could appear to trigger progress in already requested AMC actions.
- In practice this looked like subprocess startup or completion handling being deferred until Nautilus processed another UI event.
- Normal file opens became fast and reliable once process creation moved back into the Nautilus callback.

## Error Reporting

- `amc` should own its command error reporting.
- The CLI now supports `--gui`, and `report_error(...)` prints to stderr and optionally shows a `zenity` error dialog.
- The Nautilus extension should still log command stdout/stderr and lifecycle events, but it should not duplicate AMC command-failure dialogs when `amc --gui ...` is used.

## Practical Guidance

- For Nautilus-triggered AMC commands, prefer:
  - immediate external process spawn in the callback
  - background waiting/log collection
  - `amc --gui ...` for user-facing command errors
- Be careful drawing conclusions from synchronous Nautilus callback behavior alone; some failure/reporting paths may appear only after a later Nautilus interaction if process management is structured poorly.
