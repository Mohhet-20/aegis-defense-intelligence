"""Verify every audit hash chain (tamper evidence) and print the chain heads.

    python scripts/verify_audit_chain.py                 # human-readable
    python scripts/verify_audit_chain.py --json          # machine-readable, for monitoring
    python scripts/verify_audit_chain.py --expect heads.json   # also compare with saved heads

Exit status: 0 every chain intact (and matches --expect), 1 a chain is broken or a
saved head does not match, 2 usage error. Read-only: it never writes to the database.

Keep the printed heads (chain, seq, hash) somewhere the database administrator cannot
change -- a ticket, an e-mail, a write-once bucket. Later, `--expect` with that file
shows whether history was rewritten wholesale (every hash recomputed), which the chain
alone cannot reveal. A saved head is matched if the chain still contains that link with
that hash; newer links are fine.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.audit import AuditRecord  # noqa: E402
from app.services import audit_chain  # noqa: E402


def _check_expected(db, expected: list[dict]) -> list[str]:
    problems = []
    for head in expected:
        row = db.execute(select(AuditRecord).where(AuditRecord.chain_key == head["chain_key"],
                                                   AuditRecord.chain_seq == head["head_seq"])).scalar_one_or_none()
        if head["head_seq"] == 0:
            continue
        if row is None:
            problems.append(f"{head['chain_key']}: saved link {head['head_seq']} no longer exists")
        elif row.record_hash != head["head_hash"]:
            problems.append(f"{head['chain_key']}: link {head['head_seq']} has a different hash than the saved copy "
                            "(history was rewritten)")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--expect", type=Path, help="JSON from an earlier --json run (or its 'chains' list)")
    args = ap.parse_args()
    with SessionLocal() as db:
        reports = [audit_chain.verify_chain(db, key).as_dict() for key in audit_chain.all_chain_keys(db)]
        problems = []
        if args.expect:
            saved = json.loads(args.expect.read_text(encoding="utf-8"))
            problems = _check_expected(db, saved["chains"] if isinstance(saved, dict) else saved)
    ok = all(r["intact"] for r in reports) and not problems
    if args.json:
        print(json.dumps({"intact": ok, "chains": reports, "expectation_problems": problems}, indent=2))
    else:
        if not reports:
            print("no audit chains yet")
        for r in reports:
            state = "intact" if r["intact"] else f"BROKEN at link {r['first_failure']['seq']}: {r['first_failure']['reason']}"
            print(f"{r['chain_key']}: {state}; {r['rows_checked']} links, head {r['head_seq']} {r['head_hash']}"
                  + (f"; {r['unchained_rows']} older unchained rows" if r["unchained_rows"] else ""))
        for p in problems:
            print(f"MISMATCH {p}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
