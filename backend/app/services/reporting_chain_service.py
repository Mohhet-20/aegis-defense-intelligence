"""Reporting chains: which evidence repeats, cites or shares an origin with which, and what that does to
corroboration. See app/models/bayes_chains.py.

Links point from a report to its source. Following them from a case's evidence reaches the origins: the
reports that cite nothing further. A loop of reports citing each other has no origin outside itself; it is
treated as one origin and flagged as circular reporting. Only evidence the caller can see is followed.

- apparent: how many evidence items the case holds; independent: how many distinct origins they come from.
- shared origins: two or more of the case's items trace to one origin, so they do not corroborate each other.
- false confirmation: an item graded 1 (confirmed by other sources) with no other case item from a
  different origin.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.bayes_chains import REPORTING_RELATIONS, ReportingLink
from app.models.evidence import Evidence
from app.models.investigation import Investigation
from app.services import audit_service, evidence_registry_service as registry, investigation_links_service as links
from app.services.workspace_errors import conflict, invalid, not_found

MAX_NODES = 2000


def _audit(db: Session, user: AuthenticatedUser, action: str, evidence_id: str, request_id: Optional[str], **meta) -> None:
    audit_service.record(db, action=f"evidence.{action}", actor_user_id=user.id, organization_id=user.organization_id,
                         target_type="evidence", target_id=evidence_id, request_id=request_id, context_metadata=meta)


def _link_out(r: ReportingLink) -> dict:
    return {"id": r.id, "evidence_id": r.evidence_id, "source_evidence_id": r.source_evidence_id, "relation": r.relation, "note": r.note}


def link(db: Session, user: AuthenticatedUser, evidence_id: str, *, source_evidence_id: str, relation: str, note: str,
         request_id: Optional[str]) -> ReportingLink:
    ev = registry.get_evidence_for_user(db, user, evidence_id)
    src = registry.get_evidence_for_user(db, user, source_evidence_id)
    if ev.id == src.id:
        raise invalid("A report cannot be its own source.")
    if relation not in REPORTING_RELATIONS:
        raise invalid(f"Relation must be one of: {', '.join(REPORTING_RELATIONS)}.")
    note = (note or "").strip()
    if len(note) > 500:
        raise invalid("The note is longer than 500 characters.")
    if db.scalar(select(ReportingLink.id).where(ReportingLink.evidence_id == ev.id, ReportingLink.source_evidence_id == src.id)):
        raise conflict("These two reports are already linked.")
    r = ReportingLink(organization_id=ev.organization_id, evidence_id=ev.id, source_evidence_id=src.id, relation=relation, note=note,
                      created_by_user_id=user.id)
    db.add(r)
    db.flush()
    _audit(db, user, "reporting_link", ev.id, request_id, source_evidence_id=src.id, relation=relation)
    return r


def unlink(db: Session, user: AuthenticatedUser, evidence_id: str, link_id: str, request_id: Optional[str]) -> None:
    ev = registry.get_evidence_for_user(db, user, evidence_id)
    r = db.get(ReportingLink, link_id)
    if r is None or r.evidence_id != ev.id:
        raise not_found("Reporting link")
    _audit(db, user, "reporting_unlink", ev.id, request_id, source_evidence_id=r.source_evidence_id)
    db.delete(r)
    db.flush()


def links_of(db: Session, user: AuthenticatedUser, evidence_id: str) -> dict:
    ev = registry.get_evidence_for_user(db, user, evidence_id)
    rows = list(db.scalars(select(ReportingLink).where(or_(ReportingLink.evidence_id == ev.id, ReportingLink.source_evidence_id == ev.id))))
    other = {r.source_evidence_id if r.evidence_id == ev.id else r.evidence_id for r in rows}
    evs = {e.id: e for e in db.scalars(select(Evidence).where(Evidence.id.in_(other)))} if other else {}
    out = {"sources": [], "repeated_by": []}
    for r in rows:
        mine = r.evidence_id == ev.id
        e = evs.get(r.source_evidence_id if mine else r.evidence_id)
        if e is None or not registry.evidence_visible(user, e):
            continue
        out["sources" if mine else "repeated_by"].append({**_link_out(r), "other": {"id": e.id, "title": e.title}})
    return out


def _sccs(nodes: list[str], edges: dict[str, set[str]]) -> dict[str, int]:
    """Tarjan's strongly connected components, iteratively. Returns node -> component index."""
    index, low, on, stack, comp = {}, {}, set(), [], {}
    counter = [0]
    n_comp = 0
    for root in nodes:
        if root in index:
            continue
        work = [(root, iter(sorted(edges.get(root, ()))))]
        index[root] = low[root] = counter[0]; counter[0] += 1
        stack.append(root); on.add(root)
        while work:
            v, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]; counter[0] += 1
                    stack.append(w); on.add(w)
                    work.append((w, iter(sorted(edges.get(w, ())))))
                    advanced = True
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                while True:
                    w = stack.pop(); on.discard(w)
                    comp[w] = n_comp
                    if w == v:
                        break
                n_comp += 1
    return comp


def origins(case_ids: list[str], edges: dict[str, set[str]]) -> tuple[dict[str, set[int]], dict[int, list[str]]]:
    """For each case item, the sink components (origins) it traces to; and each component's members."""
    nodes = list(dict.fromkeys([*case_ids, *edges, *(w for ws in edges.values() for w in ws)]))
    comp = _sccs(nodes, edges)
    members: dict[int, list[str]] = defaultdict(list)
    for n, c in comp.items():
        members[c].append(n)
    cedges: dict[int, set[int]] = defaultdict(set)
    for v, ws in edges.items():
        for w in ws:
            if comp[v] != comp[w]:
                cedges[comp[v]].add(comp[w])
    memo: dict[int, set[int]] = {}

    def sinks(c: int) -> set[int]:
        # Tarjan numbers components in reverse topological order, so successors are already numbered lower.
        if c not in memo:
            nxt = cedges.get(c)
            memo[c] = {c} if not nxt else set().union(*(sinks(d) for d in sorted(nxt)))
        return memo[c]

    for c in sorted(members):  # bottom-up keeps recursion shallow
        sinks(c)
    return {i: sinks(comp[i]) for i in case_ids}, dict(members)


def analyse(db: Session, user: AuthenticatedUser, inv: Investigation) -> dict:
    case_ev = [r["row"] for r in links.effective_records(db, inv)
               if r["record_type"] == "evidence" and r["row"] is not None and registry.evidence_visible(user, r["row"])]
    case_ids = list(dict.fromkeys(e.id for e in case_ev))
    known: dict[str, Evidence] = {e.id: e for e in case_ev}
    edges: dict[str, set[str]] = defaultdict(set)
    link_rows: list[ReportingLink] = []
    frontier = set(case_ids)
    seen = set()
    while frontier and len(seen) < MAX_NODES:  # follow sources outward, then reports of those sources
        seen |= frontier
        rows = list(db.scalars(select(ReportingLink).where(ReportingLink.organization_id == inv.organization_id,
                                                           or_(ReportingLink.evidence_id.in_(frontier), ReportingLink.source_evidence_id.in_(frontier)))))
        new_ids = {x for r in rows for x in (r.evidence_id, r.source_evidence_id)} - set(known)
        for e in db.scalars(select(Evidence).where(Evidence.id.in_(new_ids))) if new_ids else []:
            if registry.evidence_visible(user, e):
                known[e.id] = e
        nxt = set()
        for r in rows:
            if r.evidence_id in known and r.source_evidence_id in known and r.source_evidence_id not in edges[r.evidence_id]:
                edges[r.evidence_id].add(r.source_evidence_id)
                link_rows.append(r)
                nxt |= {r.evidence_id, r.source_evidence_id}
        frontier = nxt - seen
    item_origins, members = origins(case_ids, {k: v for k, v in edges.items() if v})
    by_origin: dict[int, list[str]] = defaultdict(list)
    for i in case_ids:
        for o in item_origins[i]:
            by_origin[o].append(i)
    node = lambda i: {"id": i, "title": known[i].title, "in_case": i in set(case_ids), "credibility": known[i].info_credibility}  # noqa: E731
    clusters = []
    for o, items in sorted(by_origin.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        mem = members[o]
        clusters.append({"origin": [node(m) for m in sorted(mem, key=lambda m: known[m].title)], "circular": len(mem) > 1,
                         "items": [node(i) for i in items], "shared": len(items) > 1})
    cycles = [[node(m) for m in sorted(mem, key=lambda m: known[m].title)] for c, mem in members.items() if len(mem) > 1]
    false_conf = []
    for e in case_ev:
        if e.info_credibility != "1" or e.id in {f["id"] for f in false_conf}:
            continue
        independent = [o for o in case_ids if o != e.id and not (item_origins[o] & item_origins[e.id])]
        if not independent:
            false_conf.append(node(e.id))
    independent_origins = len(set().union(*item_origins.values())) if item_origins else 0
    return {"apparent": len(case_ids), "independent": independent_origins,
            "shared_clusters": sum(1 for c in clusters if c["shared"]), "clusters": clusters, "cycles": cycles,
            "false_confirmations": false_conf, "links": [_link_out(r) for r in link_rows],
            "nodes": [node(i) for i in known if i in set(case_ids) or any(i in (r.evidence_id, r.source_evidence_id) for r in link_rows)]}
