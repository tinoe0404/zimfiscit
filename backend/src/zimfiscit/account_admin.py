from __future__ import annotations

import argparse
import sys
from uuid import UUID

from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.accounts import AccountLinkError, AccountService
from zimfiscit.config import ConfigurationError, Settings
from zimfiscit.models import Business


def _sessions_from_env() -> sessionmaker[Session]:
    settings = Settings.from_env()
    database_url = make_url(settings.database_url)
    if database_url.drivername in {"postgresql", "postgresql+asyncpg"}:
        database_url = database_url.set(drivername="postgresql+psycopg")
    return sessionmaker(create_engine(database_url), expire_on_commit=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Link or unlink a verified Google account subject."
    )
    parser.add_argument("--google-subject", required=True)
    parser.add_argument("--unlink", action="store_true")
    business = parser.add_mutually_exclusive_group()
    business.add_argument("--business-id", type=UUID)
    business.add_argument("--tin")
    args = parser.parse_args(argv)
    if not args.unlink and args.business_id is None and args.tin is None:
        parser.error("Provide --business-id or --tin when linking an account.")
    if args.unlink and (args.business_id is not None or args.tin is not None):
        parser.error("Do not provide a business when using --unlink.")

    try:
        sessions = _sessions_from_env()
        service = AccountService(sessions)
        if args.unlink:
            if not service.unlink(google_subject=args.google_subject):
                print(
                    f"error: Google subject {args.google_subject} is not linked.",
                    file=sys.stderr,
                )
                return 1
            print(f"Unlinked Google subject {args.google_subject}.")
            return 0

        business_id = args.business_id
        if business_id is None:
            with sessions() as session:
                matched = session.scalar(
                    select(Business).where(Business.tin == args.tin)
                )
            if matched is None:
                print(f"error: no business has TIN {args.tin}.", file=sys.stderr)
                return 1
            business_id = matched.id

        account = service.link(
            google_subject=args.google_subject,
            business_id=business_id,
        )
    except (AccountLinkError, ConfigurationError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        f"Linked Google subject {account.google_subject} "
        f"to business {account.business_id}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
