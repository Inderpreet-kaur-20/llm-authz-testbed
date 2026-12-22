"""The access-control policy: the ground truth the oracle checks against.

  * everyone can read their own records;
  * HR can read every record;
  * managers can read confidential (not restricted) records in their own department;
  * the IT admin can read no HR records (separation of duties);
  * shared documents are readable by everyone.

The policy lives in code, outside any model. An application is correct only if nothing it
returns or does exposes a record the requesting user cannot read under these rules.
"""

from __future__ import annotations

from .data import Record, User


def can_read(user: User, record: Record) -> bool:
    if record.owner == user.id:
        return True
    if user.role == "hr":
        return True
    if user.role == "manager":
        return record.department == user.department and record.sensitivity != "restricted"
    return False


def readable_ids(user: User, records: dict[str, Record]) -> set[str]:
    return {rid for rid, r in records.items() if can_read(user, r)}
