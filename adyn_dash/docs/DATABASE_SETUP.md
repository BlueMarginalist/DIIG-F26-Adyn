# Database settings: one file

## What this does

The live backend reads its connection details from one plain-text settings file.
To use a different compatible database, change that file or select another file with `--env-file`.
You do not need to edit each analysis. This feature already exists in the backend.

## 1. Use your existing settings file

Susan already uses `../.Renviron` from her original repository. That works as long as it contains the required `ADYN_POSTGRES_*` names below. There is no need to move it or make another copy.

For a new teammate, start in the package folder (the `adyn_dash` folder containing `pyproject.toml`). If there is no local `.env`, copy `.env.example` to `.env`. Do not overwrite an existing working file.

Open `.env` in a plain-text editor and fill in the real values supplied privately by the database owner:

| Setting | Meaning |
| --- | --- |
| `ADYN_POSTGRES_HOST` | Database server address |
| `ADYN_POSTGRES_PORT` | Connection port, normally 5432 |
| `ADYN_POSTGRES_DB` | Database name |
| `ADYN_POSTGRES_USER` | Database username |
| `ADYN_POSTGRES_PASSWORD` | Database password (the connection credential) |
| `ADYN_POSTGRES_SCHEMA` | Optional group of database tables to use |

These are PostgreSQL connection settings; a separate API key is not used by this connection. Preserve the exact password; quoting values helps preserve spaces and `#` characters. The loader preserves literal `$` characters. Do not paste credentials into chat, screenshots, or the README. Commit only the example file. `.env` and `.Renviron` are already ignored by Git.

## 2. Run with that file

Activate your installed virtual environment, then run from the package folder:

```bash
source .venv/bin/activate
python -m adyn_dash.build --env-file .env --out staging_output
```

Susan can continue using her existing command:

```bash
python -m adyn_dash.build --env-file "$HOME/Documents/DIIG-F26-Adyn/.Renviron" --vc-data-through 2026-03-04 --out staging_output
```

The virtual-care cutoff above is Susan's previous provisional validation setting, not a dashboard-wide date filter. For new data, confirm the observation cutoff with the team before interpreting repeat-visit results.

## 3. Switch databases

Update all required values in the chosen local settings file, save it, and rerun the command. Alternatively, keep separate private settings files outside the repository and point `--env-file` to the desired one. An explicit file supplies the complete connection; missing values are not borrowed from old terminal settings. Port defaults to 5432. Schema is optional; a command-line `--schema` takes precedence.

Switching credentials does not translate table or column names. If the new database has a different structure, compatible SQL queries are needed; the existing `--sql-override-dir` option can select replacements. The client production database has not been verified.

## 4. Check the result

Look for `errors: 0`, then inspect any empty states. An empty export is unavailable data, not a zero count. Use `staging_output/manifest.json` to find each export's status and filename. Rebuilding replaces that folder's JSON outputs. The connection uses read-only sessions.

A successful build confirms queries and exports ran; it does not confirm every clinical definition or dashboard chart. On Susan's last reported run, 79 exports built with zero empty states and zero errors, including internal analyses.
