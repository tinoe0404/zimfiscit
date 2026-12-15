from __future__ import annotations

import argparse
import getpass
import sys
from uuid import UUID

from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.accounts import AccountLinkError, AccountService
from zimfiscit.config import ConfigurationError, Settings
from zimfiscit.models import Business
from zimfiscit.passwords import MIN_PASSWORD_LENGTH


def _sessions_from_env() -> sessionmaker[Session]:
    settings = Settings.from_env()
    database_url = make_url(settings.database_url)
    if database_url.drivername in {"postgresql", "postgresql+asyncpg"}:
        database_url = database_url.set(drivername="postgresql+psycopg")
    return sessionmaker(create_engine(database_url), expire_on_commit=False)


def _read_password(value: str | None) -> str:
    if value is not None:
        return value
    first = getpass.getpass("Password: ")
    second = getpass.getpass("Confirm password: ")
    if first != second:
        raise AccountLinkError("Passwords do not match.")
    if len(first) < MIN_PASSWORD_LENGTH:
        raise AccountLinkError(
            f"Password must contain at least {MIN_PASSWORD_LENGTH} characters."
        )
    return first


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create, reset, or remove a dashboard email/password account."
    )
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", help="Omit to be prompted securely.")
    parser.add_argument("--name")
    parser.add_argument("--unlink", action="store_true")
    parser.add_argument("--reset-password", action="store_true")
    business = parser.add_mutually_exclusive_group()
    business.add_argument("--business-id", type=UUID)
    business.add_argument("--tin")
    args = parser.parse_args(argv)
    if not args.unlink and not args.reset_password:
        if args.business_id is None and args.tin is None:
            parser.error("Provide --business-id or --tin when creating an account.")
    if (args.unlink or args.reset_password) and (
        args.business_id is not None or args.tin is not None
    ):
        parser.error(
            "Do not provide a business when using --unlink or --reset-password."
        )
    if args.unlink and args.reset_password:
        parser.error("Choose either --unlink or --reset-password.")

    try:
        sessions = _sessions_from_env()
        service = AccountService(sessions)
        if args.unlink:
            if not service.delete(email=args.email):
                print(
                    f"error: account {args.email} does not exist.",
                    file=sys.stderr,
                )
                return 1
            print(f"Deleted dashboard account {args.email}.")
            return 0

        password = _read_password(args.password)
        if args.reset_password:
            if not service.set_password(email=args.email, password=password):
                print(
                    f"error: account {args.email} does not exist.",
                    file=sys.stderr,
                )
                return 1
            print(f"Reset password for dashboard account {args.email}.")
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

        account = service.create(
            email=args.email,
            password=password,
            business_id=business_id,
            name=args.name,
        )
    except (AccountLinkError, ConfigurationError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        f"Created dashboard account {account.email} "
        f"linked to business {account.business_id}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
