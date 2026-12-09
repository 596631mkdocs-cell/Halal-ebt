"""De commando's van live op papier, en de wacht bij het logboek vóór de dagelijkse run en vóór het meten.

Alles op verzonnen koersen. De commando's lezen hier geen koersbestanden: de markten van
vóór live en de wisselkoers komen uit ``livehulp`` en ``duelhulp``.
"""

import json
from datetime import date, datetime, timedelta

import pytest

from duelhulp import WEINIG, eurusd, speel
from livehulp import KNIP, Klok, NepBronnen, Telmodel, moment, vooraf
from halal_ebt.gevoel import draai, generale, live, naspelen
from halal_ebt.gevoel.deelnemers import A1, A2
from halal_ebt.gevoel.draai import Geweigerd, vastgelegd_live
from halal_ebt.gevoel.markten import VOLGORDE
from halal_ebt.kern import UTC, vingerafdruk
from halal_ebt.logboek import Logboek

SCHOON = "2021-11-01"  # de eerste dag van de schone tijd in deze tests
EERSTE = date(2021, 12, 1)  # de aangemelde eerste live dag


def datamap(map_):
    """Een map met de bestanden waar de vier reeksen uit komen. De inhoud doet er hier niet toe, de vingerafdruk wel."""
    for naam in draai.bestanden(map_):
        (map_ / naam).parent.mkdir(parents=True, exist_ok=True)
        (map_ / naam).write_text(f"verzonnen inhoud van {naam}\n", encoding="utf-8")
    return map_


class Boek:
    """Een logboek dat de test stap voor stap vult. Elke regel valt een minuut na de vorige, te beginnen in oktober 2021."""

    def __init__(self, map_, namen=("A1", "A2")):
        (map_ / "voorregistraties").mkdir(parents=True)
        (map_ / "voorregistraties" / "A1.md").write_text("de tekst\n", "utf-8")
        self.logboek = Logboek(map_ / "logboek.jsonl")
        self.tijd = datetime(2021, 10, 1, 8, tzinfo=UTC)
        for naam in namen:
            self.logboek.registreer_hypothese(naam, "De handelaar op gevoel", "voorregistraties/A1.md", "2021-10-01", self.nu())

    def nu(self) -> datetime:
        self.tijd += timedelta(minutes=1)
        return self.tijd

    def leg_vast(self, naam: str, onderwerp: str, keuze: dict) -> None:
        self.logboek.leg_vast(naam, onderwerp, keuze, self.nu())

    def geheugentest(self, naam: str, schoon: str | None = SCHOON) -> None:
        self.leg_vast(naam, draai.ONDERWERP_GEHEUGENTEST, {"kennisgrens": schoon and "2021-09", "schone_tijd_begint": schoon})

    def inrichting(self, naam: str, data, **anders) -> None:
        self.leg_vast(naam, live.ONDERWERP, {"vast": live.vast(), "bestanden": draai.vingerafdrukken(data), **anders})

    def naspelen(self, naam: str, data, uit=None, *, uitkomst: bool = True) -> int:
        """Alles wat vóór het naspelen in het logboek hoort, de aanmelding als kluistoets, en de uitkomst."""
        laatste = {markt: KNIP.isoformat() for markt in VOLGORDE}
        self.leg_vast(naam, generale.ONDERWERP, {"vast": generale.vast()})
        self.leg_vast(naam, generale.ONDERWERP_UITSLAG, {"werkt": True})
        self.leg_vast(
            naam,
            draai.ONDERWERP_NASPELEN,
            {"vast": naspelen.vast(), "eerste": SCHOON, "laatste": laatste, "bestanden": draai.vingerafdrukken(data)},
        )
        poging = self.logboek.registreer_poging(
            naam, {"arena": "naspelen"}, SCHOON, KNIP.isoformat(), kluis=True, tijd=self.nu()
        )["nr"]
        if uitkomst:
            kasboek = None if uit is None else vingerafdruk(naspelen.paden(uit, naspelen.ARENA, naam)["kasboek"].read_bytes())
            self.logboek.registreer_uitkomst(poging, {"oordeel": "geen oordeel", "kasboek": kasboek}, self.nu())
        return poging

    def meld_live_aan(self, naam: str, eerste: date = EERSTE, *, maanden=live.MEETMOMENTEN, op: datetime | None = None, **anders) -> dict:
        """Meld live aan met de meetmomenten die bij de eerste live dag horen. Geeft per meetmoment het nummer van de poging."""
        if op is not None:
            self.tijd = max(self.tijd, op)
        nummers = {}
        for aantal in maanden:
            dag = anders.get("tot", {}).get(aantal, live.meetdagen(eerste)[aantal]).isoformat()
            begin = anders.get("begin", {}).get(aantal, eerste).isoformat()
            nummers[aantal] = self.logboek.registreer_poging(
                naam, {"arena": "live", "maanden": aantal, "tot": dag}, begin, dag, kluis=anders.get("kluis", False), tijd=self.nu()
            )["nr"]
        return nummers


@pytest.fixture
def verzonnen(monkeypatch):
    """De commando's lezen hier geen koersbestanden: ze krijgen de verzonnen markten van vóór live."""
    monkeypatch.setattr(draai.markten, "markten", lambda map_: vooraf())
    monkeypatch.setattr(draai.laders, "ecb_reeks", lambda pad, reeks: eurusd())


class Run:
    """De dagelijkse run via het commando, met verzonnen bronnen, een klok die de test zet en per deelnemer één model."""

    def __init__(self, data, staat, logboek: Logboek, naspelen_uit=None):
        self.data, self.staat, self.logboek, self.naspelen_uit = data, staat, logboek, naspelen_uit
        self.klok = Klok(moment(2))
        self.bronnen = NepBronnen(self.klok)
        self.modellen = {"A1": Telmodel(A1), "A2": Telmodel(A2)}

    def __call__(self, tijd: datetime, deelnemers=(A1, A2)) -> tuple[int, str]:
        self.klok.zet(tijd)
        return draai.draai_live(
            list(deelnemers),
            self.data,
            self.staat,
            self.logboek,
            lambda deelnemer: self.modellen[deelnemer.naam],
            naspelen_uit=self.naspelen_uit,
            bronnen=self.bronnen,
            klok=self.klok,
            apart_proces=False,
        )

    def dagen(self, eerste: int, laatste: int) -> None:
        for dag in range(eerste, laatste + 1):
            for uur, minuut in ((0, 7), (9, 10)):
                self(moment(dag, uur, minuut))

    def soorten(self, naam: str = "A1") -> list[tuple]:
        pad = self.staat / f"besluiten-{naam}.jsonl"
        regels = [json.loads(regel) for regel in pad.read_text("utf-8").splitlines()] if pad.exists() else []
        return [(regel["markt"], regel["dag"], regel["soort"]) for regel in regels]


# ------------------------------------------------------------- de wacht bij het logboek


def test_live_begint_pas_als_alles_in_het_logboek_staat(tmp_path):
    data, uit = datamap(tmp_path / "data"), tmp_path / "naspelen"
    with pytest.raises(Geweigerd, match="A1 staat niet in het logboek"):
        vastgelegd_live(Boek(tmp_path / "leeg", namen=("A2",)).logboek, A1, data)

    boek = Boek(tmp_path / "goed")
    logboek = boek.logboek
    with pytest.raises(Geweigerd, match="bij A1 geen vastlegging van: inrichting van live"):
        vastgelegd_live(logboek, A1, data)
    boek.inrichting("A1", data, vast={**live.vast(), "volgorde": "meteen"})
    with pytest.raises(Geweigerd, match=r"de keuzes in de code zijn anders dan in het logboek \(inrichting van live\)"):
        vastgelegd_live(logboek, A1, data)
    boek.inrichting("A1", data, bestanden={**draai.vingerafdrukken(data), "ecb/eurusd.csv": "99"})
    with pytest.raises(Geweigerd, match="de bestanden zijn niet dezelfde als in het logboek"):
        vastgelegd_live(logboek, A1, data)
    boek.inrichting("A1", data)
    with pytest.raises(Geweigerd, match="bij A1 geen vastlegging van: uitslag van de geheugentest"):
        vastgelegd_live(logboek, A1, data)
    boek.geheugentest("A1")

    # Wie een schone tijd heeft, speelt eerst na: live begint pas als dat een uitkomst heeft.
    with pytest.raises(Geweigerd, match="het naspelen van A1 heeft nog geen uitkomst in het logboek: live begint daarna"):
        vastgelegd_live(logboek, A1, data, uit)
    poging = boek.naspelen("A1", data, uitkomst=False)
    with pytest.raises(Geweigerd, match="het naspelen van A1 heeft nog geen uitkomst in het logboek"):
        vastgelegd_live(logboek, A1, data, uit)
    kasboek = naspelen.paden(uit, naspelen.ARENA, "A1")["kasboek"]
    logboek.registreer_uitkomst(poging, {"oordeel": "geen oordeel", "kasboek": vingerafdruk(b"de posten\n")}, boek.nu())

    # Het kasboek van het naspelen telt per kalendermaand mee voor het maandplafond: het moet er zijn, en hetzelfde zijn.
    with pytest.raises(Geweigerd, match="geef de map van het naspelen van A1 mee"):
        vastgelegd_live(logboek, A1, data)
    with pytest.raises(Geweigerd, match="het kasboek van het naspelen van A1 staat niet in"):
        vastgelegd_live(logboek, A1, data, uit)
    uit.mkdir()
    kasboek.write_bytes(b"andere posten\n")
    with pytest.raises(Geweigerd, match="is een ander dan bij de uitkomst is vastgelegd"):
        vastgelegd_live(logboek, A1, data, uit)
    kasboek.write_bytes(b"de posten\n")

    with pytest.raises(Geweigerd, match="live is voor A1 nog niet aangemeld in het logboek: eerst aanmelden, dan draaien"):
        vastgelegd_live(logboek, A1, data, uit)
    eerste = boek.meld_live_aan("A1", maanden=(3,), op=datetime(2021, 12, 1, 8, tzinfo=UTC))
    with pytest.raises(Geweigerd, match="niet aangemeld met precies de meetmomenten na 3, 6, 12 maanden"):
        vastgelegd_live(logboek, A1, data, uit)
    rest = boek.meld_live_aan("A1", maanden=(6, 12))

    vast = vastgelegd_live(logboek, A1, data, uit)
    assert vast == {
        "eerste": EERSTE,
        "meetdagen": {3: date(2022, 2, 28), 6: date(2022, 5, 31), 12: date(2022, 11, 30)},
        "einde": date(2022, 11, 30),
        "pogingen": {**eerste, **rest},
        "naspelen_uit": uit,
    }
    # De vastlegging van A1 geldt niet voor A2.
    with pytest.raises(Geweigerd, match="bij A2 geen vastlegging van: inrichting van live"):
        vastgelegd_live(logboek, A2, data, uit)

    # Verandert de data na de vastlegging, dan draait er niets.
    (data / "ecb" / "eurusd.csv").write_text("een nieuwere reeks\n", encoding="utf-8")
    with pytest.raises(Geweigerd, match="de bestanden zijn niet dezelfde"):
        vastgelegd_live(logboek, A1, data, uit)
    datamap(data)
    assert vastgelegd_live(logboek, A1, data, uit) == vast

    (tmp_path / "goed" / "voorregistraties" / "A1.md").write_text("een andere tekst\n", "utf-8")
    with pytest.raises(Geweigerd, match="het logboek klopt niet"):
        vastgelegd_live(logboek, A1, data, uit)


def test_wie_geen_schone_tijd_heeft_gaat_live_zonder_naspelen(tmp_path):
    data = datamap(tmp_path / "data")
    boek = Boek(tmp_path / "logboek")
    boek.inrichting("A2", data)
    boek.geheugentest("A2", schoon=None)
    nummers = boek.meld_live_aan("A2", op=datetime(2021, 11, 30, 20, tzinfo=UTC))  # aanmelden mag ook de avond ervoor
    vast = vastgelegd_live(boek.logboek, A2, data)
    assert vast["naspelen_uit"] is None and vast["eerste"] == EERSTE and vast["pogingen"] == nummers
    # Ook als er een map van een naspelen wordt meegegeven: hij speelde niet na, dus er telt niets mee.
    assert vastgelegd_live(boek.logboek, A2, data, tmp_path / "bestaat-niet")["naspelen_uit"] is None


@pytest.mark.parametrize(
    "anders, melding",
    [
        ({"tot": {6: date(2022, 6, 1)}}, "het meetmoment na 6 maanden van A2 hoort op 2022-05-31 te vallen"),
        ({"begin": {12: date(2021, 12, 2)}}, "de aanmeldingen van live van A2 noemen niet dezelfde eerste dag"),
        ({"kluis": True, "maanden": (3,)}, "niet aangemeld met precies de meetmomenten"),
        ({"maanden": (3, 6, 12, 3)}, "niet aangemeld met precies de meetmomenten"),
        ({"maanden": (3, 6, 9)}, "KeyError"),
        ({"op": datetime(2021, 12, 2, 0, 1, tzinfo=UTC)}, "pas na de eerste live dag aangemeld: aanmelden gaat vóór het eerste besluit"),
    ],
)
def test_een_aanmelding_van_live_die_niet_klopt_wordt_geweigerd(tmp_path, anders, melding):
    data = datamap(tmp_path / "data")
    boek = Boek(tmp_path / "logboek")
    boek.inrichting("A2", data)
    boek.geheugentest("A2", schoon=None)
    if melding == "KeyError":
        # Een meetmoment dat de voorregistratie niet kent, heeft geen datum: zo'n aanmelding is niet eens te maken.
        with pytest.raises(KeyError):
            boek.meld_live_aan("A2", **anders)
        boek.logboek.registreer_poging("A2", {"arena": "live", "maanden": 9, "tot": "2022-08-31"}, "2021-12-01", "2022-08-31", tijd=boek.nu())
        boek.meld_live_aan("A2", maanden=(3, 6))
        melding = "niet aangemeld met precies de meetmomenten"
    else:
        boek.meld_live_aan("A2", **{"op": datetime(2021, 12, 1, 8, tzinfo=UTC), **anders})
    with pytest.raises(Geweigerd, match=melding):
        vastgelegd_live(boek.logboek, A2, data)


# ------------------------------------------------------------------ de dagelijkse run


def test_de_dagelijkse_run_draait_voor_wie_volgens_het_logboek_mag(tmp_path, verzonnen):
    data, staat = datamap(tmp_path / "data"), tmp_path / "live"
    boek = Boek(tmp_path / "logboek")
    for naam in ("A1", "A2"):
        boek.inrichting(naam, data)
    boek.geheugentest("A1", schoon=None)
    boek.geheugentest("A2")
    run = Run(data, staat, boek.logboek)

    # Zolang niemand is aangemeld, raakt de run niets aan: geen bron, geen model, geen map.
    code, tekst = run(moment(2))
    assert code == 2 and tekst.startswith("geweigerd: de dagelijkse run mag voor geen enkele deelnemer draaien")
    assert "  A1 doet niet mee: live is voor A1 nog niet aangemeld in het logboek" in tekst
    assert "  A2 doet niet mee: het naspelen van A2 heeft nog geen uitkomst in het logboek: live begint daarna" in tekst
    assert run.bronnen.gevraagd == [] and not staat.exists()

    # A1 is aangemeld met 3 december als eerste dag. A2 wacht nog op zijn naspelen en wordt overgeslagen.
    boek.meld_live_aan("A1", date(2021, 12, 3), op=datetime(2021, 12, 2, 8, tzinfo=UTC))
    code, tekst = run(moment(3))  # de dagkaars van 2 december: vóór de aangemelde eerste dag
    assert code == 0 and "A1: live is nog voor geen enkele markt begonnen en er is nu niets te vragen" in tekst
    assert "  A2 doet niet mee: het naspelen van A2 heeft nog geen uitkomst" in tekst
    assert run.soorten() == [] and run.modellen["A1"].gesteld == 0

    code, tekst = run(moment(4))
    assert code == 0 and tekst.startswith("Live op papier, run van 2021-12-04T00:07:00Z:") and "Klaar." in tekst
    assert run.soorten() == [
        ("bitcoin", "2021-12-03", "begin"),
        ("bitcoin", "2021-12-03", "gevraagd"),
        ("ether", "2021-12-03", "begin"),
        ("ether", "2021-12-03", "gevraagd"),
    ]
    assert run.modellen["A2"].gesteld == 0 and not (staat / "besluiten-A2.jsonl").exists()
    # Alleen wie gevraagd wordt, draait: met alleen A2 is de run geweigerd.
    code, tekst = run(moment(4, 0, 30), deelnemers=[A2])
    assert code == 2 and "A1" not in tekst.replace("A1.md", "")


def test_wie_al_live_was_en_niet_meer_mag_blijft_niet_onopgemerkt(tmp_path, verzonnen):
    data, staat = datamap(tmp_path / "data"), tmp_path / "live"
    boek = Boek(tmp_path / "logboek")
    for naam in ("A1", "A2"):
        boek.inrichting(naam, data)
        boek.geheugentest(naam, schoon=None)
        boek.meld_live_aan(naam, date(2021, 12, 1), op=datetime(2021, 12, 1, 8, tzinfo=UTC))
    run = Run(data, staat, boek.logboek)
    code, tekst = run(moment(2))
    assert code == 0 and ("bitcoin", "2021-12-01", "gevraagd") in run.soorten("A1") and run.soorten("A2") == run.soorten("A1")

    # Bij A2 komt een aanmelding bij die niet klopt. A1 draait door, maar de run is niet stil klaar.
    boek.meld_live_aan("A2", date(2021, 12, 2), maanden=(3,), op=datetime(2021, 12, 2, 8, tzinfo=UTC))
    code, tekst = run(moment(3))
    assert code == 2 and "  Klaar." in tekst
    assert "  A2 doet niet mee: de aanmeldingen van live van A2 noemen niet dezelfde eerste dag" in tekst
    assert tekst.endswith("  LET OP: A2 was al live en mag nu niet meer meedoen: zoek eerst uit waarom")
    assert ("bitcoin", "2021-12-02", "gevraagd") in run.soorten("A1")
    assert ("bitcoin", "2021-12-02", "gevraagd") not in run.soorten("A2")
    # Wie nog niet begonnen was en wordt overgeslagen, is geen alarm: dat is de gewone gang van zaken.
    code, tekst = Run(data, tmp_path / "leeg", boek.logboek)(moment(3))
    assert code == 0 and "LET OP" not in tekst and "  A2 doet niet mee" in tekst


def test_live_na_het_naspelen_telt_zijn_kosten_mee_en_stopt_bij_een_ander_kasboek(tmp_path, verzonnen):
    data, staat, uit = datamap(tmp_path / "data"), tmp_path / "live", tmp_path / "naspelen"
    speel(A1, uit, markten=vooraf(), laatste=KNIP)
    boek = Boek(tmp_path / "logboek")
    boek.inrichting("A1", data)
    boek.geheugentest("A1")
    boek.naspelen("A1", data, uit)
    boek.meld_live_aan("A1", op=datetime(2021, 12, 1, 8, tzinfo=UTC))
    run = Run(data, staat, boek.logboek, naspelen_uit=uit)

    code, tekst = run(moment(2), deelnemers=[A1])
    assert code == 0 and ("bitcoin", "2021-12-01", "gevraagd") in run.soorten()
    # Zonder de map van het naspelen, of met een kasboek waar iets bij is gekomen, draait de run niet.
    zonder = Run(data, staat, boek.logboek)
    code, tekst = zonder(moment(2, 0, 30), deelnemers=[A1])
    assert code == 2 and "geef de map van het naspelen van A1 mee" in tekst
    kasboek = naspelen.paden(uit, naspelen.ARENA, "A1")["kasboek"]
    kasboek.write_bytes(kasboek.read_bytes() + kasboek.read_bytes().splitlines(keepends=True)[-1])
    code, tekst = run(moment(2, 0, 40), deelnemers=[A1])
    assert code == 2 and "het kasboek van het naspelen van A1 is een ander dan bij de uitkomst is vastgelegd" in tekst


# ------------------------------------------------------------------------- het meten


def test_meten_via_het_commando_met_en_zonder_de_lat(tmp_path, verzonnen, monkeypatch):
    # De meetmomenten liggen in deze test een paar dagen na de eerste live dag in plaats van maanden.
    kort = {3: 4, 6: 6, 12: 8}
    monkeypatch.setattr(live, "meetdagen", lambda eerste: {maanden: eerste + timedelta(days=dagen) for maanden, dagen in kort.items()})
    data, staat, uit = datamap(tmp_path / "data"), tmp_path / "live", tmp_path / "naspelen"
    speel(A1, uit, markten=vooraf(), laatste=KNIP)
    boek = Boek(tmp_path / "logboek")
    boek.inrichting("A1", data)
    boek.geheugentest("A1")
    boek.naspelen("A1", data, uit)
    nummers = boek.meld_live_aan("A1", op=datetime(2021, 12, 1, 8, tzinfo=UTC))
    assert vastgelegd_live(boek.logboek, A1, data, uit)["einde"] == date(2021, 12, 9)
    run = Run(data, staat, boek.logboek, naspelen_uit=uit)
    run.dagen(2, 5)
    run(moment(6))

    def meet(tot: date, **keuzes) -> tuple[int, str]:
        return draai.meet_live(
            A1, data, staat, boek.logboek, tot=tot, ecb=data / "ecb" / "eurusd.csv", naspelen_uit=uit,
            apart_proces=False, willekeurige_handelaren=WEINIG, **keuzes,
        )  # fmt: skip

    voor = {pad.name: pad.read_bytes() for pad in staat.iterdir()}
    logboek_voor = boek.logboek.pad.read_bytes()

    # Een controle van de opstelling kan op elke dag: aantallen en controles, geen uitslag, en er komt geen bestand bij.
    code, tekst = meet(date(2021, 12, 3), zonder_lat=True)
    assert code == 0 and tekst.startswith("Live op papier van A1 (claude-haiku-5-5), 2021-12-01 tot en met 2021-12-03:")
    assert tekst.endswith("Dit is een controle van de opstelling, geen meetmoment: de lat is niet uitgerekend.")
    assert "KLOPT NIET" not in tekst and "min vasthouden" not in tekst
    assert {pad.name: pad.read_bytes() for pad in staat.iterdir()} == voor

    # De lat rekent alleen op een aangemelde meetdag.
    code, tekst = meet(date(2021, 12, 4))
    assert code == 2 and tekst == (
        "geweigerd: 2021-12-04 is geen meetdag van A1 (2021-12-05, 2021-12-07, 2021-12-09): de lat rekent alleen op een meetdag"
    )
    assert {pad.name: pad.read_bytes() for pad in staat.iterdir()} == voor

    code, tekst = meet(date(2021, 12, 5))
    assert code == 0, tekst
    verslag = json.loads((staat / "live-A1-2021-12-05.json").read_text("utf-8"))
    assert verslag["samenvatting"] == tekst and verslag["klopt"] and verslag["tot"] == "2021-12-05"
    assert verslag["lat"]["stukken"] == ["naspelen", "live"]
    assert (verslag["lat"]["eerste_dag"], verslag["lat"]["laatste_dag"]) == ("2021-11-01", "2021-12-05")
    besluiten = verslag["lat"]["punten"]["6_honderd_besluiten_per_markt"]["besluiten_per_markt"]
    # Het naspelen telt 22 beursdagen en 30 dagen. Live begon voor de munten op 1 december en voor de metalen op
    # de eerste beursdag waarop de run draaide, 2 december; 4 en 5 december zijn weekend.
    assert besluiten == {"goud": 22 + 2, "zilver": 22 + 2, "bitcoin": 30 + 5, "ether": 30 + 5}
    assert f"niet met {live.lat.WILLEKEURIGE_HANDELAREN}: dit is niet de lat uit de voorregistratie" in tekst
    # Meten vraagt niets en legt niets vast: de boeken van live en het logboek zijn onveranderd.
    na = {pad.name: pad.read_bytes() for pad in staat.iterdir()}
    assert {naam: inhoud for naam, inhoud in na.items() if naam != "live-A1-2021-12-05.json"} == voor
    assert boek.logboek.pad.read_bytes() == logboek_voor and run.modellen["A1"].gesteld == 2 * 2 + 2 * 5
    assert nummers == {3: nummers[3], 6: nummers[3] + 1, 12: nummers[3] + 2}

    # Een meetdag waarvoor de run nog niet gedraaid heeft: eerst draaien, dan meten.
    code, tekst = meet(date(2021, 12, 7))
    assert code == 4 and "KLOPT NIET" in tekst and "draai eerst de dagelijkse run" in tekst
    assert not (staat / "live-A1-2021-12-07.json").exists()

    # Wie aan een boek zit, valt bij het meten door de mand.
    pad = staat / "besluiten-A1.jsonl"
    regels = pad.read_text("utf-8").splitlines()
    pad.write_text("\n".join(regels[:1] + regels[2:]) + "\n", "utf-8")
    code, tekst = meet(date(2021, 12, 3), zonder_lat=True)
    assert code == 4 and "KLOPT NIET" in tekst


def test_meten_zonder_naspelen_rekent_de_lat_over_live_alleen(tmp_path, verzonnen, monkeypatch):
    monkeypatch.setattr(live, "meetdagen", lambda eerste: {3: eerste + timedelta(days=4), 6: eerste + timedelta(days=6), 12: eerste + timedelta(days=8)})
    data, staat = datamap(tmp_path / "data"), tmp_path / "live"
    boek = Boek(tmp_path / "logboek")
    boek.inrichting("A2", data)
    boek.geheugentest("A2", schoon=None)
    boek.meld_live_aan("A2", op=datetime(2021, 12, 1, 8, tzinfo=UTC))
    run = Run(data, staat, boek.logboek)
    run.dagen(2, 5)
    run(moment(6))
    code, tekst = draai.meet_live(
        A2, data, staat, boek.logboek, tot=date(2021, 12, 5), ecb=data / "ecb" / "eurusd.csv", apart_proces=False,
        willekeurige_handelaren=WEINIG,
    )  # fmt: skip
    assert code == 0, tekst
    verslag = json.loads((staat / "live-A2-2021-12-05.json").read_text("utf-8"))
    assert verslag["lat"]["stukken"] == ["live"] and verslag["klopt"] and verslag["deelnemer"] == "A2"


# ----------------------------------------------------------------------- het commando


def test_het_commando_weigert_zonder_vastlegging_en_zegt_wat_het_nodig_heeft(tmp_path, capsys):
    data, staat = datamap(tmp_path / "data"), tmp_path / "live"
    boek = Boek(tmp_path / "logboek", namen=("A2",))
    vast = ["--data", str(data), "--logboek", str(boek.logboek.pad)]
    ecb = ["--ecb", str(data / "ecb" / "eurusd.csv")]
    for argumenten, woord in (
        (["live", *vast], "--staat is nodig voor live"),
        (["meet", *vast, "--deelnemer", "A1", "--tot", "2021-12-05", *ecb], "--staat is nodig voor live"),
        (["meet", *vast, "--staat", str(staat), "--tot", "2021-12-05", *ecb], "geef precies één --deelnemer"),
        (["meet", *vast, "--staat", str(staat), "--deelnemer", "A1", "--deelnemer", "A2", "--tot", "2021-12-05", *ecb], "geef precies één --deelnemer"),
        (["meet", *vast, "--staat", str(staat), "--deelnemer", "A1", *ecb], "--tot en --ecb zijn nodig om te meten"),
        (["meet", *vast, "--staat", str(staat), "--deelnemer", "A1", "--tot", "2021-12-05"], "--tot en --ecb zijn nodig om te meten"),
        (["meet", *vast, "--staat", str(staat), "--deelnemer", "A1", "--tot", "5 december", *ecb], "argument --tot"),
    ):
        with pytest.raises(SystemExit) as gestopt:
            draai._hoofd(argumenten)
        assert gestopt.value.code == 2 and woord in capsys.readouterr().err

    assert draai._hoofd(["live", *vast, "--staat", str(staat)]) == 2
    uitvoer = capsys.readouterr()
    assert uitvoer.out == "" and uitvoer.err.startswith("geweigerd: de dagelijkse run mag voor geen enkele deelnemer draaien")
    assert "A1 doet niet mee: A1 staat niet in het logboek" in uitvoer.err
    assert "A2 doet niet mee: in het logboek staat bij A2 geen vastlegging van: inrichting van live" in uitvoer.err
    assert draai._hoofd(["live", *vast, "--staat", str(staat), "--deelnemer", "A2"]) == 2
    assert "A1" not in capsys.readouterr().err

    assert draai._hoofd(["meet", *vast, "--staat", str(staat), "--deelnemer", "A1", "--tot", "2021-12-05", *ecb]) == 2
    assert capsys.readouterr().err.strip() == "geweigerd: A1 staat niet in het logboek: eerst vastleggen, dan meten"
    assert draai._hoofd(["meet", *vast, "--staat", str(staat), "--deelnemer", "A2", "--tot", "2021-12-05", *ecb, "--zonder-lat"]) == 2
    assert "geweigerd: in het logboek staat bij A2 geen vastlegging van: inrichting van live" in capsys.readouterr().err
    assert not staat.exists()


def test_het_commando_drukt_bij_een_onverwachte_fout_geen_getallen_af(tmp_path, capsys, monkeypatch):
    def kapot(*vast, **keuzes):
        raise ZeroDivisionError("de koers 1834.25 gedeeld door 0,0")

    monkeypatch.setattr(draai, "draai_live", kapot)
    monkeypatch.setattr(draai, "meet_live", kapot)
    vast = ["--data", str(tmp_path), "--logboek", str(tmp_path / "logboek.jsonl"), "--staat", str(tmp_path / "live")]
    for argumenten in (["live", *vast], ["meet", *vast, "--deelnemer", "A1", "--tot", "2021-12-05", "--ecb", "x"]):
        assert draai._hoofd(argumenten) == 5
        uitvoer = capsys.readouterr()
        assert uitvoer.out == "" and "1834" not in uitvoer.err and "Traceback" not in uitvoer.err
        assert uitvoer.err.strip() == "gestopt door een onverwachte fout (ZeroDivisionError): de koers # gedeeld door #"
