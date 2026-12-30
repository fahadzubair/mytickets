import pytest

from standsense import feeds

ATTENDANCE = "email,full_name,games_last_season,usual_party,distance_miles\n"
SALES = "order_id,buyer_email,ticket_type,order_total,days_before_game\n"
PROFILES = "First,Last,Email Address,food_spend_per_game,company_invoice,marketing_ok\n"


@pytest.fixture
def load(tmp_path):
    def run(attendance="", sales="", profiles=""):
        (tmp_path / "attendance.csv").write_text(ATTENDANCE + attendance)
        (tmp_path / "sales.csv").write_text(SALES + sales)
        (tmp_path / "profiles.csv").write_text(PROFILES + profiles)
        return feeds.load(tmp_path)
    return run


def test_three_files_become_one_fan(load):
    fans, _ = load(
        " ADA@example.com ,Ada Birch,9,2,10\n",
        'A1,ada@example.com,Premium,"$1,250.00",30\n',
        "Ada,Birch,Ada@Example.com,42.5,Y,yes\n",
    )
    assert len(fans) == 1
    fan = fans[0]
    assert (fan.games, fan.food, fan.company, fan.spent) == (9, 42.5, True, 1250)
    assert fan.km == pytest.approx(16.09, abs=0.01)
    assert fan.bought == {"premium"}


def test_the_same_order_is_counted_once(load):
    fans, reports = load(sales="A1,ada@example.com,Single,$50.00,3\n" * 2)
    assert fans[0].spent == 50
    assert reports[1].repeats == 1


@pytest.mark.parametrize("row, problem", [
    ("nope,Ada Birch,1,1,1\n", "not a valid email"),
    ("ada@example.com,Ada Birch,many,1,1\n", "'many' is not a number"),
    ("ada@example.com,Ada Birch,-4,1,1\n", "out of range"),
    ("ada@example.com,Ada Birch\n", "Row 2"),
])
def test_bad_rows_are_reported_and_leave_no_trace(load, row, problem):
    fans, reports = load(attendance=row)
    assert fans == []
    assert problem in reports[0].problems[0]


@pytest.mark.parametrize("answers, allowed", [
    (["yes"], True), (["no"], False), ([""], False), (["yes", "no"], False), (["no", "yes"], False),
])
def test_only_a_clear_yes_allows_contact(load, answers, allowed):
    fans, _ = load(profiles="".join(f"Ada,Birch,ada@example.com,5,N,{a}\n" for a in answers))
    assert fans[0].may_contact is allowed


def test_a_missing_column_stops_the_import(tmp_path, load):
    load()
    (tmp_path / "sales.csv").write_text("order_id,who\nA1,ada@example.com\n")
    with pytest.raises(ValueError, match="sales.csv has no column"):
        feeds.load(tmp_path)


def test_sample_files_are_all_invented_people():
    for club in ("harbour", "kestrel"):
        fans, _ = feeds.load(feeds.DATA / club)
        assert fans and all(f.email.endswith("@example.com") for f in fans)
