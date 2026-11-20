"""
Seed script to import CareTeam mock data into PostgreSQL.

Reads `mock-data/care-teams/*.json` (each file is a JSON array of CareTeam objects in the
simplified snake_case shape - the same field names as the ORM / plain API) and creates
CareTeam resources with their child rows (participants + roles, identifiers, categories,
reason codes/references, managing organizations, telecoms, notes).

Conventions:
  * Public ID comes from `care_team_pub_seq` (starts at 420000).
  * Tenant scoped: `--org-id` is REQUIRED. Idempotency lookups and `--clean` only touch that
    org's rows. A team is identified by (org_id, name, subject_id).
  * Idempotent by default: existing teams are skipped. `--clean` deletes the matching teams
    (children cascade) then re-seeds. `--dry-run` rolls everything back.
  * References to other resources (subject, participant member, ...) are stored as public
    `<type>/<id>` columns - no existence check, per project convention.

Usage:
    uv run python scripts/seed_care_teams.py --org-id <org-id>
    uv run python scripts/seed_care_teams.py --org-id <org-id> --dry-run
    uv run python scripts/seed_care_teams.py --org-id <org-id> --clean
"""

from __future__ import annotations

import argparse
import asyncio
import glob
import json
import os
import sys
from datetime import datetime
from typing import Any

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.models.care_team.care_team import (
    CareTeamCategory,
    CareTeamIdentifier,
    CareTeamManagingOrganization,
    CareTeamModel,
    CareTeamNote,
    CareTeamParticipant,
    CareTeamParticipantRole,
    CareTeamReasonCode,
    CareTeamReasonReference,
    CareTeamTelecom,
)
from app.models.care_team.enums import (
    CareTeamParticipantMemberType,
    CareTeamReasonReferenceType,
    CareTeamStatus,
)
from app.models.enums import EncounterReferenceType, OrganizationReferenceType, SubjectReferenceType

# JSON key -> (child model, enum coercions {column: EnumClass}, datetime columns)
CHILD_LISTS: dict[str, tuple[type, dict[str, type], tuple[str, ...]]] = {
    "identifiers": (CareTeamIdentifier, {}, ("period_start", "period_end")),
    "categories": (CareTeamCategory, {}, ()),
    "reason_codes": (CareTeamReasonCode, {}, ()),
    "reason_references": (CareTeamReasonReference, {"reference_type": CareTeamReasonReferenceType}, ()),
    "managing_organizations": (CareTeamManagingOrganization, {"reference_type": OrganizationReferenceType}, ()),
    "telecoms": (CareTeamTelecom, {}, ("period_start", "period_end")),
    "notes": (CareTeamNote, {}, ("time",)),
}
TEAM_ENUMS = {
    "status": CareTeamStatus,
    "subject_type": SubjectReferenceType,
    "encounter_type": EncounterReferenceType,
}
TEAM_SCALARS = (
    "status", "name", "subject_type", "subject_id", "subject_display",
    "encounter_type", "encounter_id", "encounter_display", "period_start", "period_end",
)
TEAM_DATETIMES = ("period_start", "period_end")
PARTICIPANT_SCALARS = (
    "member_type", "member_id", "member_display",
    "on_behalf_of_type", "on_behalf_of_id", "on_behalf_of_display",
    "period_start", "period_end",
)
NESTED_KEYS = {"participants", "roles", *CHILD_LISTS}


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _build(src: dict[str, Any], keys: tuple[str, ...], enums: dict[str, type], dts: tuple[str, ...]) -> dict[str, Any]:
    """Validate keys against the allowed columns and coerce enums / datetimes."""
    out: dict[str, Any] = {}
    for k, v in src.items():
        if k in NESTED_KEYS:
            continue
        if k not in keys:
            raise ValueError(f"Unknown field {k!r} in care team data")
        if v is None:
            continue
        if k in enums:
            v = enums[k](v)
        elif k in dts:
            v = _dt(v)
        out[k] = v
    return out


def _load(data_dir: str) -> list[dict[str, Any]]:
    base = data_dir if os.path.isabs(data_dir) else os.path.join(REPO_ROOT, data_dir)
    files = sorted(glob.glob(os.path.join(base, "*.json")))
    if not files:
        print(f"[ERROR] No JSON files found in: {base}", file=sys.stderr)
        sys.exit(1)
    print(f"[INFO] Found {len(files)} file(s) in: {base}")
    teams: list[dict[str, Any]] = []
    for f in files:
        with open(f, "r", encoding="utf-8") as fp:
            teams.extend(json.load(fp))
    return teams


async def _find_existing(session: AsyncSession, org_id: str, team: dict[str, Any]) -> CareTeamModel | None:
    stmt = select(CareTeamModel).where(
        CareTeamModel.org_id == org_id,
        CareTeamModel.name == team.get("name"),
        CareTeamModel.subject_id == team.get("subject_id"),
    )
    return (await session.execute(stmt)).scalars().first()


async def seed(data_dir: str, org_id: str, user_id: str | None, status: str | None, clean: bool, dry_run: bool) -> None:
    teams = _load(data_dir)

    engine = create_async_engine(settings.FHIR_DATABASE_URL, echo=False)
    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    summary: list[tuple[str, int, str, int]] = []

    async with session_maker() as session:
        print(f"[INFO] Seeding care teams for org_id: {org_id}")

        if clean:
            removed = 0
            for team in teams:
                existing = await _find_existing(session, org_id, team)
                if existing:
                    print(f"  [CLEAN] Deleting '{existing.name}' (ID: {existing.care_team_id})")
                    await session.delete(existing)
                    removed += 1
            await session.flush()
            print(f"[CLEAN] Removed {removed} care team(s).\n")

        for team in teams:
            name = team.get("name")
            n_participants = len(team.get("participants", []))
            existing = await _find_existing(session, org_id, team)
            if existing:
                print(f"  [SKIP] '{name}' already exists (ID: {existing.care_team_id})")
                summary.append((name, existing.care_team_id, "Existing (reused)", n_participants))
                continue

            pub_id = (await session.execute(text("SELECT nextval('care_team_pub_seq')"))).scalar()
            fields = _build(team, TEAM_SCALARS, TEAM_ENUMS, TEAM_DATETIMES)
            if status:
                fields["status"] = CareTeamStatus(status)
            row = CareTeamModel(care_team_id=pub_id, user_id=user_id, org_id=org_id, created_by=user_id, **fields)

            for key, (model, enums, dts) in CHILD_LISTS.items():
                cols = tuple(c.name for c in model.__table__.columns if c.name not in ("id", "care_team_id", "org_id"))
                for child in team.get(key, []):
                    getattr(row, key).append(model(org_id=org_id, **_build(child, cols, enums, dts)))

            for p in team.get("participants", []):
                participant = CareTeamParticipant(
                    org_id=org_id,
                    **_build(
                        p,
                        PARTICIPANT_SCALARS,
                        {"member_type": CareTeamParticipantMemberType, "on_behalf_of_type": OrganizationReferenceType},
                        ("period_start", "period_end"),
                    ),
                )
                for role in p.get("roles", []):
                    participant.roles.append(
                        CareTeamParticipantRole(
                            org_id=org_id,
                            **_build(role, ("coding_system", "coding_code", "coding_display", "text"), {}, ()),
                        )
                    )
                row.participants.append(participant)

            session.add(row)
            summary.append((name, pub_id, "Created", n_participants))

        await session.flush()
        if dry_run:
            await session.rollback()
            print("\n[DRY RUN] Rolled back all changes without saving to DB.")
        else:
            await session.commit()
            print("\n[SUCCESS] All records committed successfully to database.")

    await engine.dispose()

    print("\n" + "=" * 78)
    print("                      CARE TEAM SEEDING SUMMARY")
    print("=" * 78)
    print(f"{'Name':<34} {'Public ID':<10} {'Participants':<13} {'Status'}")
    print("-" * 78)
    for name, pid, st, n in summary:
        print(f"{name:<34} {pid:<10} {n:<13} {st}")
    print("=" * 78 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed FHIR R4 CareTeam resources from mock data.")
    parser.add_argument("--data-dir", default="mock-data/care-teams", help="Folder of JSON files (default: mock-data/care-teams)")
    parser.add_argument("--org-id", required=True, help="Tenant organization ID to seed into (required)")
    parser.add_argument("--user-id", default=None, help="User ID for audit metadata (optional)")
    parser.add_argument(
        "--status",
        choices=[e.value for e in CareTeamStatus],
        default=None,
        help="Override status of every seeded team (default: keep each team's own status)",
    )
    parser.add_argument("--clean", action="store_true", help="Delete matching existing teams for this org before seeding")
    parser.add_argument("--dry-run", action="store_true", help="Run without committing")
    a = parser.parse_args()
    asyncio.run(seed(a.data_dir, a.org_id, a.user_id, a.status, a.clean, a.dry_run))


if __name__ == "__main__":
    main()
