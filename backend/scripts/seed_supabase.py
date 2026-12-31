"""Initialize a fresh Supabase demo database from its current IST business date."""

import argparse
import json
from pathlib import Path

from fastapi import HTTPException

from backend.app.services.supabase import supabase_rpc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, help="Load local Supabase server credentials.")
    args = parser.parse_args()
    if args.env_file is not None:
        if not args.env_file.is_file():
            parser.error("The environment file does not exist.")
        from dotenv import load_dotenv

        load_dotenv(args.env_file)
    try:
        result = supabase_rpc("seed_demo", {})
    except HTTPException as error:
        parser.exit(1, f"Seed failed: {error.detail}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
