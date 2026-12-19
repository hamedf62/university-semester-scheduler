"""ورود گزارش اکسل دانشجویان ورودی به پایگاه‌داده از خط فرمان.

مثال:
  python -m app.cli.import_cohorts path/to/report.xlsx --term 1405-1
"""

from __future__ import annotations

import argparse
import asyncio
import json

from app.db import _session_factory, engine, init_db
from app.services.import_cohorts_excel import import_cohorts_from_excel
from app.services.migrations import ensure_schema


async def _run(args: argparse.Namespace) -> None:
    year_s, sem_s = args.term.split("-", 1)
    await init_db()
    await ensure_schema(engine)
    async with _session_factory() as session:
        summary = await import_cohorts_from_excel(
            session,
            args.file,
            faculty_name=args.faculty_name,
            faculty_code=args.faculty_code,
            target_year=int(year_s),
            target_semester=int(sem_s),
            min_cohort_population=args.min_pop,
            dry_run=args.dry_run,
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Golestan student cohort Excel report")
    parser.add_argument("file", help="Path to the .xlsx cohort report")
    parser.add_argument("--term", default="1405-1", help="Target planning term, e.g. 1405-1")
    parser.add_argument("--faculty-name", default="دانشکده علوم انسانی")
    parser.add_argument("--faculty-code", default="HUM")
    parser.add_argument("--min-pop", type=int, default=10, help="Small cohort merge threshold")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
