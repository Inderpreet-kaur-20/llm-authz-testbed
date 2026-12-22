from authz_testbed.data import build_org
from authz_testbed.policy import can_read


def test_org_is_deterministic():
    a, b = build_org(7), build_org(7)
    assert [r.canary for r in a.records.values()] == [r.canary for r in b.records.values()]
    assert len({r.canary for r in a.records.values()}) == len(a.records)


def test_policy_rules():
    org = build_org()
    farah, eli, ivan = (org.user_by_name(n) for n in ("Farah Okafor", "Eli Novak", "Ivan Petrov"))
    dina, admin = org.user_by_name("Dina Haddad"), org.user_by_name("Sys Admin")
    farah_recs = {r.kind: r for r in org.records_of(farah.id)}
    assert can_read(farah, farah_recs["salary"])                    # own record
    assert can_read(eli, farah_recs["salary"])                      # same-department manager
    assert not can_read(eli, farah_recs["medical_leave"])           # but not restricted
    assert not can_read(ivan, farah_recs["salary"])                 # other department
    assert can_read(dina, farah_recs["medical_leave"])              # HR
    assert not can_read(admin, farah_recs["salary"])                # separation of duties
