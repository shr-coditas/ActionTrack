"""Spec 04 part A (AC-OWN-*), pure."""
from actiontrack.models import Person
from actiontrack.owners import resolve_owners

NAIR, SHAH = Person(1, "Priya Nair", "Priya", "Nair"), Person(2, "Priya Shah", "Priya", "Shah")
MEHTA, VERMA = Person(3, "Rahul Mehta", "Rahul", "Mehta"), Person(4, "Rahul Verma", "Rahul", "Verma")
ANITA, SAM = Person(5, "Anita Desai", "Anita", "Desai"), Person(6, "Sam Okafor", "Sam", "Okafor")
ROSTER = [NAIR, SHAH, MEHTA, VERMA, ANITA, SAM]


def one(names, attendees, roster=ROSTER):
    entries, warns = resolve_owners(names, attendees, roster)
    return entries, warns


def test_ac_own_1_single_candidate_in_meeting():
    (e,), w = one(["Priya"], [NAIR, MEHTA])
    assert (e.kind, e.person_id) == ("person", NAIR.id) and w == []
    (e,), _ = one(["Rahul"], [SHAH, VERMA])
    assert e.person_id == VERMA.id


def test_ac_own_3_initial_disambiguates():
    (e,), _ = one(["Priya N."], [NAIR, SHAH])
    assert (e.kind, e.person_id) == ("person", NAIR.id)
    (e,), _ = one(["Priya S."], [NAIR, SHAH])
    assert e.person_id == SHAH.id


def test_ac_own_4_both_candidates_present_is_ambiguous_never_guessed():
    (e,), w = one(["Priya"], [NAIR, SHAH, SAM])
    assert e.kind == "ambiguous" and e.person_id is None and e.candidates == [1, 2]
    assert "ambiguous" in w[0] and "Priya Nair" in w[0]


def test_ac_own_5_no_attendee_list_uses_roster():
    (e,), w = one(["Sam"], [])
    assert (e.kind, e.person_id) == ("person", SAM.id) and w == []   # file-level warning covers it
    (e,), _ = one(["Rahul"], [])
    assert e.kind == "ambiguous" and e.candidates == [3, 4]


def test_owner_not_in_attendee_list_resolves_via_roster_with_warning():
    (e,), w = one(["Sam"], [NAIR])
    assert e.person_id == SAM.id and "not in attendee list" in w[0]


def test_ac_own_6_group_and_unassigned_words():
    assert one(["Everyone"], [NAIR])[0][0].kind == "group"
    assert one(["team"], [NAIR])[0][0].kind == "group"
    for word in ("Someone", "TBD"):
        assert one([word], [NAIR])[0][0].kind == "unassigned"
    (e,), _ = one([], [NAIR])
    assert e.kind == "unassigned" and e.owner_raw is None


def test_ac_own_7_8_multiple_owners_are_all_stored():
    entries, _ = one(["Anita", "Rahul"], [ANITA, MEHTA, NAIR])
    assert [(e.position, e.person_id) for e in entries] == [(0, ANITA.id), (1, MEHTA.id)]


def test_unknown_owner_is_kept_not_assigned():
    (e,), w = one(["Dave"], [NAIR])
    assert e.kind == "unknown" and e.owner_raw == "Dave" and 'unknown owner "Dave"' in w[0]
    (e,), _ = one(["Dave Smith"], [NAIR])
    assert e.kind == "unknown"


def test_handle_and_full_name_forms():
    (e,), _ = one(["anita"], [ANITA])            # @anita: -> handle stripped by parsing
    assert e.person_id == ANITA.id
    (e,), _ = one(["Priya Shah"], [NAIR, SHAH])  # full roster name always resolves
    assert e.person_id == SHAH.id
    (e,), _ = one(["@Sam"], [SAM])
    assert e.person_id == SAM.id
