#!/usr/bin/env python3
"""The feedback people sent on deutsche-segelliga.de (Stories S-9, A-15), read from production.

    scripts/feedback.py list                # the open messages, newest first, as JSON
    scripts/feedback.py list --all          # handled ones too
    scripts/feedback.py list --who          # with the sender's name and address — to answer
    scripts/feedback.py handled 7 9 --yes   # mark 7 and 9 handled, as the office's button does

Reads over SSH with psql inside production's database container, in a READ ONLY
transaction: nothing here can change production except `handled`, which sets the same flag
as *Office › Feedback* and writes an audit_log row saying who did it from here. The `/feedback`
skill (`.claude/skills/feedback/`) is what calls this.

The sender is left out unless `--who` asks: the repository is public, and nothing a
person wrote is ever committed or put in an issue with their name.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import subprocess
import sys

HOST = os.environ.get("SBL_DEPLOY_HOST", "sbl@178.104.43.254")
DB_CONTAINER = os.environ.get("SBL_PROD_DB_CONTAINER", "segelliga-db-1")


def psql(sql: str) -> str:
    """Run ``sql`` in production's database; its output, unaligned and tuples only."""
    command = (
        f"docker exec -i {DB_CONTAINER} sh -c "
        '\'psql -X -q -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" -d "$POSTGRES_DB"\''
    )
    result = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", HOST, command], input=sql, capture_output=True, text=True
    )
    if result.returncode:
        sys.exit(f"feedback: on {HOST}: {result.stderr.strip() or result.returncode}")
    return result.stdout.strip()


def listing(everything: bool, who: bool) -> list[dict]:
    sender = ", 'name', u.display_name, 'email', u.email" if who else ""
    where = "" if everything else "WHERE NOT f.handled"
    rows = psql(
        f"""BEGIN READ ONLY;
SELECT coalesce(json_agg(row ORDER BY (row->>'id')::int DESC), '[]') FROM (
  SELECT json_build_object(
    'id', f.id, 'created_at', f.created_at, 'category', f.category, 'message', f.message,
    'path', f.path, 'locale', f.locale, 'app_version', f.app_version,
    'viewport', concat_ws('x', f.viewport_width, f.viewport_height),
    'user_agent', f.user_agent, 'handled', f.handled{sender}) AS row
  FROM feedback f JOIN app_user u ON u.id = f.user_id {where}
) rows;
COMMIT;"""
    )
    return json.loads(rows.splitlines()[-1])


def mark_handled(ids: list[int]) -> None:
    actor = f"scripts/feedback.py ({getpass.getuser()})"
    values = ", ".join(str(i) for i in ids)
    done = psql(
        f"""BEGIN;
WITH marked AS (
  UPDATE feedback SET handled = true, updated_at = now()
  WHERE id IN ({values}) AND NOT handled RETURNING id
), logged AS (
  INSERT INTO audit_log (entity_type, entity_id, action, actor, payload, created_at, updated_at)
  SELECT 'feedback', id, 'handled', '{actor}', '{{"handled": true}}', now(), now() FROM marked
  RETURNING entity_id
)
SELECT coalesce(string_agg(entity_id::text, ' '), '') FROM logged;
COMMIT;"""
    )
    print(f"marked handled: {done.splitlines()[-1] if done else 'none (already handled?)'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    shown = commands.add_parser("list", help="the feedback, newest first, as JSON")
    shown.add_argument("--all", action="store_true", help="handled messages too")
    shown.add_argument("--who", action="store_true", help="with the sender's name and address")
    handled = commands.add_parser("handled", help="mark messages handled")
    handled.add_argument("ids", nargs="+", type=int)
    handled.add_argument("--yes", action="store_true", help="the user said so")
    args = parser.parse_args()

    if args.command == "list":
        json.dump(listing(args.all, args.who), sys.stdout, ensure_ascii=False, indent=2)
        print()
    elif not args.yes:
        sys.exit("feedback: marking writes to production — only on the user's word, with --yes")
    else:
        mark_handled(args.ids)


if __name__ == "__main__":
    main()
