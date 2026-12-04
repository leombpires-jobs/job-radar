"""Labels for the map and charts (scraper/labels.py): field, level, place, remote/hybrid.
    python -m pytest -q tests/test_labels.py"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))
import labels as L  # noqa: E402


@pytest.mark.parametrize("title,field", [
    ("Junior Software Developer C#", "sw"),
    ("Test Automation Engineer", "testauto"),
    ("Software Tester", "test"),
    ("Data Analist", "data"),
    ("Bioinformatician plant breeding", "bio"),
    ("Data scientist plantveredeling", "bio"),
    ("LIMS specialist", "labsw"),
    ("Functioneel applicatiebeheerder", "itsup"),
    ("Servicedesk medewerker", "itsup"),
    ("Unity developer", "game"),
    ("Game QA tester", "gameqa"),
    ("IT traineeship Java", "trainee"),
    ("Solution Architect", "itother"),
    ("Cybersecurity Adviseur", "itother"),
    ("Scrum Master", "itother"),
    # traineeship lists: data science / analytics titles and graduate programmes are his fields too
    ("Data Science and Data Analytics Graduate", "trainee"),
    ("Traineeship Business Analytics & Management", "data"),
    ("Data science consultant", "data"),
    ("Traineeship Actuarieel Specialist", "other"),
    ("Magazijnmedewerker", "logistics"),
    ("Operator 3-ploegendienst", "production"),
    ("Analist QC laboratorium", "lab"),
    # a traineeship that isn't about IT is not an IT traineeship
    ("Business traineeship", "other"),
])
def test_field_from_title(title, field):
    assert L.field_of(title) == field


def test_scope_keeps_board_jobs_out_of_step_up_fields():
    # an IT board: what reads as building work or office work is IT here
    assert L.field_of("Projectleider Infra") == "technical"
    assert L.field_of("Projectleider Infra", scope="it") == "itother"
    assert L.field_of("Medewerker klantenservice", scope="it") == "itother"
    # the named IT fields stay as they are
    assert L.field_of("Functioneel beheerder", scope="it") == "itsup"
    assert L.field_of("Data Analist", scope="it") == "data"
    # on an IT board every traineeship is an IT traineeship
    assert L.field_of("Business traineeship", scope="it") == "trainee"
    # a games board: everything is games; testing there is game QA
    assert L.field_of("QA Tester", scope="games") == "gameqa"
    assert L.field_of("QA internship - 1st half 2027", scope="games") == "gameqa"
    assert L.field_of("Office Manager", scope="games") == "game"
    assert L.field_of("Software Developer", scope="games") == "game"
    # a bioinformatics list
    assert L.field_of("Research assistant soil microbiomes", scope="bio") == "bio"


def test_every_field_has_a_track_and_the_dev_ones_include_other_it():
    info = L.field_info()
    assert info[-1]["id"] == "other"
    assert {f["track"] for f in info} == {"dev", "stepup"}
    assert next(f for f in info if f["id"] == "itother")["track"] == "dev"


@pytest.mark.parametrize("title,text,level", [
    ("Junior/Medior Java Developer", "", "junior"),
    ("Medior tester", "", "medior"),
    ("Senior Data Engineer", "", "senior"),
    ("IT Traineeship", "", "trainee"),
    ("Afstudeerstage software", "", "intern"),
    ("Developer", "Minimaal 5 jaar ervaring met .NET", "senior"),
    ("Developer", "Geen ervaring nodig, wel motivatie", "junior"),
    ("Developer", "", "unknown"),
    # ranges count from their lower end
    ("Developer", "Utrecht · 0 - 2 jaar ervaring · HBO", "junior"),
    ("Developer", "1 - 3 jaar ervaring", "junior"),
    ("Developer", "3-5 years of experience", "medior"),
    ("Developer", "5 - 10 jaar ervaring", "senior"),
    # ...but a range from beginner far up is an ad for any level, not a junior job
    ("Test Automation Engineer", "Utrecht · 0 - 5 jaar ervaring · HBO · € 6.950 per maand", "open"),
    ("Developer", "0 - 25 jaar ervaring", "open"),
    ("Developer", "1 - 10 years of experience", "open"),
    ("Developer", "0 - 3 jaar ervaring", "junior"),
    # the title still wins
    ("Junior Developer", "0 - 5 jaar ervaring", "junior"),
])
def test_level(title, text, level):
    assert L.level_of(title, text) == level


def test_place_and_remote():
    lab = L.label("Software Developer Zwolle", "Hybride werken, 2 dagen thuis")
    assert lab["place"] == "Zwolle" and lab["lat"] and lab["remote"] == "hybrid"
    assert L.label("Developer", "Fully remote")["remote"] == "remote"
    assert L.label("Developer", "", scope="it")["field"] == "sw"


def test_open_level_sits_between_junior_and_medior():
    ids = [lv["id"] for lv in L.level_info()]
    assert ids.index("junior") < ids.index("open") < ids.index("medior")
