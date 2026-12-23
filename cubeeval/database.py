"""The database the website reads: every model, and every cube a model played.

The run files under runs/ stay the record of what happened. Each one is also
sent here, to a Supabase project, so the Leaderboard and Watch pages show a
cube as soon as it is finished. The tables are set up by database.sql.

Reading needs only the address and the publishable key below, which the pages
use too. Writing needs the project's secret key, in the environment variable
SUPABASE_SECRET_KEY. Without it nothing is sent, and

    python3 -m cubeeval upload

sends everything later. Sending a run twice changes nothing.
"""

import json
import os
import urllib.error
import urllib.request

URL = "https://qyyjygkdwobvsbdomcza.supabase.co"
PUBLISHABLE_KEY = "sb_publishable_P1Nzz8lVXHJBCxfy26mcDQ_gfUOXIsa"
SECRET_KEY_ENV = "SUPABASE_SECRET_KEY"
WAIT_SECONDS = 60


class DatabaseError(Exception):
    """The database could not be reached or refused what was sent."""


def can_write():
    """True when the secret key is at hand."""
    return bool(os.environ.get(SECRET_KEY_ENV))


def put(table, rows):
    """Add rows to a table, replacing any that are already there."""
    if not can_write():
        raise DatabaseError(f"Set {SECRET_KEY_ENV} to the project's secret key to write to the database.")
    request = urllib.request.Request(
        f"{URL}/rest/v1/{table}", data=json.dumps(rows).encode(), method="POST",
        headers={"apikey": os.environ[SECRET_KEY_ENV], "Content-Type": "application/json",
                 "Prefer": "resolution=merge-duplicates,return=minimal"})
    try:
        urllib.request.urlopen(request, timeout=WAIT_SECONDS).close()
    except urllib.error.HTTPError as error:
        raise DatabaseError(f"The database refused the {table} rows ({error.code}): {error.read().decode()[:300]}")
    except OSError as error:
        raise DatabaseError(f"The database could not be reached: {error}")


def model_row(model):
    """A model from models.toml as a row of the models table."""
    price_in, price_out = model.price or (None, None)
    return {"name": model.name, "label": model.label or model.name, "size": model.size, "open": model.open,
            "price_in": price_in, "price_out": price_out, "logo": model.logo}


def run_row(run_id, data):
    """A saved ladder cube as a row of the model_runs table."""
    result, tokens = data["result"], data["result"].get("tokens") or {}
    return {
        "id": run_id,
        "model": data["player"]["name"],
        "rules_version": data["rules_version"],
        "ladder": data["ladder"]["id"],
        "cube": data["ladder"]["cube"],
        "level": data["ladder"]["level"],
        "started": data["started"],
        "solved": bool(result["solved"]),
        "submitted": bool(result["submitted"]),
        "moves": result["moves"],
        "looks": result["looks"],
        "seconds": result["elapsed"],
        "tokens_in": tokens.get("in"),
        "tokens_out": tokens.get("out"),
        "record": data,
    }


def send_models(models):
    """Send every model in models.toml."""
    put("models", [model_row(model) for model in models.values()])


def send_run(run_id, data):
    """Send one ladder cube. A model's single trial run is not part of the site and is not sent."""
    if data.get("ladder") and not data["player"]["person"]:
        put("model_runs", [run_row(run_id, data)])
        return True
    return False
