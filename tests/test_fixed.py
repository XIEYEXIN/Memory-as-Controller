from test_lanes import fixture, run, SHOW, A, TIME, raw
from spatial_agent.mac import fixed


def test_covered_and_restricted():
    case=fixture([SHOW,A,'NO_ALTERNATIVE',SHOW,A])
    case[1]['configurable']['agent_config'].mac_variant='v3-fixed'
    assert run(case)[0]==raw(SHOW)
    samples=[x for x in case[2] if x[0].startswith('lanes_')]
    assert len(samples)==5
    checks=case[3][0]['checks']
    assert [r['status'] for r in checks]==['valid','invalid','family_already_covered','abstained','invalid','invalid']
    assert fixed.matches(4,TIME['tool']) and not fixed.matches(1,'vlm.locate_bad')


def test_free_and_recovery():
    for draws in (['bad']*3+[A,'bad','bad'],['bad']*6+[A]):
        case=fixture(draws)
        case[1]['configurable']['agent_config'].mac_variant='v3-fixed'
        assert run(case)[0]==raw(A)
