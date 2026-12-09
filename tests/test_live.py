"""Arena 5, live op papier: de dagelijkse run, het besluitenboek, de getuige en het meten.

Alles op verzonnen koersen, met verzonnen bronnen en een klok die de test zelf zet. Live
draait een jaar lang zonder toezicht en elk besluit valt maar één keer. Wat er mis kan
gaan, moet daarom hier aan het licht komen: een run die niet draait, een run die
halverwege omvalt, een bron of een model dat hapert, een plafond dat op raakt, en
bestanden waar achteraf aan gezeten is.
"""

import json
import re
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from duelhulp import WEINIG, eurusd, speel
from livehulp import FORMULIER, KNIP, Opstelling, Stroomuitval, moment
from halal_ebt import laders
from halal_ebt.gevoel import bronnen, lat, live, naspelen
from halal_ebt.gevoel.deelnemers import A1, A2
from halal_ebt.kern import UTC, tekst_naar_tijd, vaste_json

DECEMBER = date(2021, 12, 1)


def op_dag(dag: int) -> date:
    return date(2021, 12, dag)


def soorten(op: Opstelling, naam: str = "A1", markt: str | None = None) -> list[tuple]:
    """Het besluitenboek in het kort: per regel de markt, de dag en het soort."""
    regels = op.regels(f"besluiten-{naam}.jsonl")
    return [(r["markt"], r["dag"], r["soort"]) for r in regels if markt is None or r["markt"] == markt]


def meet(op: Opstelling, tot: int, deelnemer=A1, **keuzes) -> live.Gemeten:
    """Meet tot en met een dag van december. Zonder ``alles`` mag een markt nog niet begonnen zijn."""
    keuzes.setdefault("apart_proces", False)
    keuzes["onvolledig"] = not keuzes.pop("alles", False)
    return live.meet(
        op.markten, deelnemer, op.staat, tot=op_dag(tot), eurusd=eurusd(), willekeurige_handelaren=WEINIG, **keuzes
    )


def bestanden(op: Opstelling) -> dict[str, bytes]:
    return {pad.name: pad.read_bytes() for pad in sorted(op.staat.iterdir())}


def herschrijf(op: Opstelling, bestand: str, nummer: int, bewerk) -> None:
    """Verander achteraf één regel van een bestand van live."""
    pad = op.staat / bestand
    regels = [json.loads(regel) for regel in pad.read_text(encoding="utf-8").splitlines()]
    bewerk(regels[nummer])
    pad.write_bytes(b"".join(vaste_json(regel) + b"\n" for regel in regels))


def altijd(positie: int):
    return lambda vraag, nummer: FORMULIER.format(positie=positie)


# ----------------------------------------------------------------------- de kalender


def test_de_amsterdamse_klok_volgt_de_europese_zomertijd():
    assert live.amsterdam(datetime(2026, 12, 9, 9, 10, tzinfo=UTC)) == datetime(2026, 12, 9, 10, 10)
    assert live.amsterdam(datetime(2027, 7, 1, 8, 10, tzinfo=UTC)) == datetime(2027, 7, 1, 10, 10)
    # De wissel valt op de laatste zondag van maart en van oktober, om 01:00 UTC.
    assert live.amsterdam(datetime(2027, 3, 28, 0, 59, tzinfo=UTC)) == datetime(2027, 3, 28, 1, 59)
    assert live.amsterdam(datetime(2027, 3, 28, 1, 0, tzinfo=UTC)) == datetime(2027, 3, 28, 3, 0)
    assert live.amsterdam(datetime(2027, 10, 31, 0, 59, tzinfo=UTC)) == datetime(2027, 10, 31, 2, 59)
    assert live.amsterdam(datetime(2027, 10, 31, 1, 0, tzinfo=UTC)) == datetime(2027, 10, 31, 2, 0)


def test_de_amsterdamse_klok_is_die_van_de_tijdzonetabel():
    zoneinfo = pytest.importorskip("zoneinfo")
    try:
        zone = zoneinfo.ZoneInfo("Europe/Amsterdam")
    except zoneinfo.ZoneInfoNotFoundError:
        pytest.skip("deze machine heeft geen tijdzonetabel")
    tijd, eind = datetime(2026, 1, 1, tzinfo=UTC), datetime(2029, 1, 1, tzinfo=UTC)
    while tijd < eind:
        assert live.amsterdam(tijd) == tijd.astimezone(zone).replace(tzinfo=None), tijd
        tijd += timedelta(minutes=30)


def test_de_beurs_is_open_op_handelsdagen_binnen_de_uren():
    open_ = live.beurs_open
    assert open_(datetime(2026, 12, 9, 9, 10, tzinfo=UTC))  # woensdag, 10:10 in Amsterdam
    assert not open_(datetime(2026, 12, 9, 8, 4, tzinfo=UTC))  # 09:04: de beurs is open, de rand nog niet voorbij
    assert open_(datetime(2026, 12, 9, 8, 5, tzinfo=UTC))
    assert open_(datetime(2026, 12, 9, 16, 24, tzinfo=UTC))
    assert not open_(datetime(2026, 12, 9, 16, 25, tzinfo=UTC))  # 17:25
    assert not open_(datetime(2026, 12, 12, 9, 10, tzinfo=UTC))  # zaterdag
    assert not open_(datetime(2026, 12, 25, 9, 10, tzinfo=UTC))  # eerste kerstdag, een vrijdag
    assert not open_(datetime(2027, 1, 1, 9, 10, tzinfo=UTC))
    assert not open_(datetime(2027, 3, 26, 9, 10, tzinfo=UTC))  # Goede Vrijdag
    assert not open_(datetime(2027, 3, 29, 8, 10, tzinfo=UTC))  # Paasmaandag, al zomertijd
    assert open_(datetime(2027, 3, 30, 8, 10, tzinfo=UTC))
    assert open_(datetime(2026, 12, 24, 12, 59, tzinfo=UTC))  # een halve dag: open tot 14:00
    assert not open_(datetime(2026, 12, 24, 13, 0, tzinfo=UTC))
    assert open_(datetime(2027, 7, 1, 8, 10, tzinfo=UTC))  # zomertijd: 10:10
    assert not open_(datetime(2027, 7, 1, 15, 25, tzinfo=UTC))  # zomertijd: 17:25


def test_de_meetdagen_liggen_drie_zes_en_twaalf_maanden_na_de_eerste_live_dag():
    assert live.meetdagen(date(2026, 12, 10)) == {3: date(2027, 3, 9), 6: date(2027, 6, 9), 12: date(2027, 12, 9)}
    assert live.maanden_later(date(2026, 11, 30), 3) == date(2027, 2, 28)  # 30 februari bestaat niet
    assert live.maanden_later(date(2027, 8, 31), 6) == date(2028, 2, 29)
    assert live.maanden_later(date(2026, 12, 31), 12) == date(2027, 12, 31)
    assert live.maanden_later(date(2026, 1, 15), 11) == date(2026, 12, 15)


# ------------------------------------------------------- wat er in het logboek komt


def test_de_keuzes_van_live_passen_in_het_logboek_en_zeggen_wat_de_code_doet():
    vast = live.vast()
    assert json.loads(json.dumps(vast)) == vast  # het past zo in het logboek
    # De getallen in de tekst zijn die van de code.
    assert "tot 23 uur na het slot" in vast["wanneer"]["later_kan_nog"] and live.LAAT == timedelta(hours=23)
    assert "tussen 09:05 en 17:25 Amsterdamse tijd (op 24 en 31 december tot 14:00)" in vast["wanneer"]["later_kan_nog"]
    assert "meer dan 50 procent" in vast["koersbron"]["meetfout"] and live.MAX_SPRONG == 0.5
    assert "later dan 5 minuten" in vast["vastleggen"] and live.GETUIGE_SPELING == timedelta(minutes=5)
    assert "minder dan 3 van de 5 herhalingen" in vast["storing"]
    assert "de dag vóór 3, 6 en 12 maanden na de eerste live dag" in vast["meetmomenten"] and live.MEETMOMENTEN == (3, 6, 12)
    assert (vast["willekeurige_handelaren"], vast["willekeur_zaad"], vast["zekerheid"]) == (
        lat.WILLEKEURIGE_HANDELAREN, lat.WILLEKEUR_ZAAD, lat.ZEKERHEID,
    )  # fmt: skip
    for ticker, _ in bronnen.TRADING212_TICKERS.values():
        assert ticker in vast["koersbron"]["metalen"]
    for paar in laders.KRAKEN_PAREN.values():
        assert paar in vast["koersbron"]["munten"]
    # Wat het naspelen al vastlegde, geldt in live woordelijk hetzelfde.
    for sleutel in ("afgebroken_tijdens_een_vraag", "fout_in_de_opzet", "modelkosten_in_euro", "dubbele_kosten"):
        assert vast[sleutel] == naspelen.vast()[sleutel]
    # De pauzes en het sturen van de getuige staan in het script dat de geplande taak start.
    script = (Path(__file__).resolve().parents[1] / "scripts" / "live.sh").read_text(encoding="utf-8")
    assert "na 10, na 20 en na 30 minuten" in vast["wanneer"]["opnieuw"] and 'PAUZES="${LIVE_PAUZES:-600 1200 1800}"' in script
    assert "naar een tak waarop de sessie van die run mag schrijven" in vast["vastleggen"]
    assert 'TAK="${LIVE_GETUIGE_TAK:-}"' in script and 'git push -q origin "$commit:refs/heads/$TAK"' in script
    assert "stuurt een volgende run het hele bestand alsnog" in vast["vastleggen"] and '[ "$blob" != "$vorige_blob" ] || return 0' in script


# ------------------------------------------------------------------ de dagelijkse run


def test_de_eerste_run_begint_live_voor_de_munten(tmp_path):
    op = Opstelling(tmp_path / "live")
    code, tekst = op.run(moment(2))

    assert code == 0 and "Klaar." in tekst
    # De dagkaars die om middernacht sloot, is van 1 december: daar hoort het besluit bij.
    assert soorten(op) == [
        ("bitcoin", "2021-12-01", "begin"),
        ("bitcoin", "2021-12-01", "gevraagd"),
        ("ether", "2021-12-01", "begin"),
        ("ether", "2021-12-01", "gevraagd"),
    ]
    assert len(op.regels("reeks-bitcoin.jsonl")) == 1 and op.regels("reeks-goud.jsonl") == []
    assert "goud: nog niet begonnen" in tekst
    assert op.modellen["A1"].gesteld == 2 and op.gemaakt == 1

    # Het begin van live ligt vast vóór de vraag uitgaat, het besluit erna, de koers van het moment daarna.
    begin, besluit = op.regels("besluiten-A1.jsonl")[:2]
    koers = op.regels("uitvoerkoers-A1.jsonl")[0]
    assert begin["nu"] == besluit["nu"] == koers["stap"] == "2021-12-02T00:00:00Z"
    assert begin["vastgelegd"] < besluit["vastgelegd"] <= koers["opent"]
    assert [regel["markt"] for regel in op.regels("uitvoerkoers-A1.jsonl")] == ["bitcoin", "ether"]

    # De kosten vallen op de dag van het besluit, niet op de dag waarop de run draaide.
    posten = op.regels("kasboek-live-A1.jsonl")
    assert len(posten) == 10 and {post["speler"] for post in posten} == {"A1"}
    assert {post["tijd"][:10] for post in posten} == {"2021-12-01"}

    # De getuige kent elke regel van het besluitenboek, zonder de inhoud.
    getuige = op.regels("getuige.jsonl")
    assert [regel["nr"] for regel in getuige] == [1, 2, 3, 4]
    assert set(getuige[0]) == {"nr", "tijd", "deelnemer", "regel", "vorige", "hash"}
    assert live.Getuige(op.staat / live.GETUIGE).problemen() == []
    assert not (op.staat / live.SLOT).exists()
    # Elke regel van het besluitenboek draagt een eigen willekeurig getal: uit de getuige is niets terug te rekenen.
    zout = [regel["zout"] for regel in op.regels("besluiten-A1.jsonl")]
    assert len(set(zout)) == 4 and all(re.fullmatch(r"[0-9a-f]{32}", getal) for getal in zout)
    ander = Opstelling(tmp_path / "nog-een-keer")
    ander.run(moment(2))
    assert soorten(ander) == soorten(op)
    assert not {regel["regel"] for regel in ander.regels("getuige.jsonl")} & {regel["regel"] for regel in getuige}


def test_wat_de_run_afdrukt_bevat_geen_koers(tmp_path):
    op = Opstelling(tmp_path / "live")
    teksten = [tekst for _, tekst in op.dagen(2, 4)]
    koersen = [
        regel[veld]
        for bestand in sorted(op.staat.glob("*.jsonl"))
        if bestand.name.startswith(("reeks-", "uitvoerkoers-"))
        for regel in op.regels(bestand.name)
        for veld in ("slot", "open")
        if veld in regel
    ]
    assert len(koersen) >= 20
    for tekst in teksten:
        assert not re.search(r"\d[.,]\d", tekst), tekst  # geen enkel getal met cijfers achter de komma
        for koers in koersen:
            assert str(koers) not in tekst and f"{koers:.2f}" not in tekst


def test_een_tweede_run_op_dezelfde_dag_verandert_niets(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.run(moment(2))
    eerst, gesteld = bestanden(op), op.modellen["A1"].gesteld

    code, tekst = op.run(moment(2, 0, 20))
    assert code == 0 and "bitcoin: vandaag al gedaan" in tekst
    code, _ = op.run(moment(2, 22, 59))  # de dag van dit besluit loopt nog
    assert code == 0
    assert bestanden(op) == eerst and op.modellen["A1"].gesteld == gesteld

    code, tekst = op.run(moment(2, 23, 1))  # nu niet meer: het wachten is op de volgende dagkaars
    assert code == 0 and "bitcoin: nu niet aan de beurt" in tekst
    assert bestanden(op) == eerst


def test_de_metalen_krijgen_hun_dagslot_van_de_run_tijdens_beurstijd(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.run(moment(2))
    op.run(moment(2, 8, 0))  # 09:00 in Amsterdam: de beurs is open, maar de rand van vijf minuten is nog niet voorbij
    assert op.regels("reeks-goud.jsonl") == [] and ("nu", ("goud", "zilver")) not in op.bronnen.gevraagd

    code, tekst = op.run(moment(2, 9, 10))
    assert code == 0 and "goud: 1 nieuwe koers in de reeks" in tekst
    (rij,) = op.regels("reeks-goud.jsonl")
    assert rij["tijd"].startswith("2021-12-02T09:10:") and rij["bron"] == "nep:goud"
    assert soorten(op, markt="goud") == [("goud", "2021-12-02", "begin"), ("goud", "2021-12-02", "gevraagd")]
    # De koers van het moment is een latere aanvraag dan het dagslot: het besluit ligt ertussen.
    besluit = op.regels("besluiten-A1.jsonl")[-3]
    (koers,) = [regel for regel in op.regels("uitvoerkoers-A1.jsonl") if regel["markt"] == "goud"]
    assert besluit["markt"] == "goud" and besluit["soort"] == "gevraagd"
    assert rij["tijd"] < besluit["vastgelegd"] <= koers["opent"] and koers["stap"] == rij["tijd"]

    # Een latere run op dezelfde dag vraagt geen tweede dagslot op.
    aanvragen = op.bronnen.gevraagd.count(("nu", ("goud", "zilver")))
    code, tekst = op.run(moment(2, 11, 0))
    assert code == 0 and "goud: vandaag al gedaan" in tekst
    assert op.bronnen.gevraagd.count(("nu", ("goud", "zilver"))) == aanvragen
    assert len(op.regels("reeks-goud.jsonl")) == 1

    # In het weekend is er geen beurs en dus geen koers.
    op.dagen(3, 5)
    assert [rij["tijd"][:10] for rij in op.regels("reeks-goud.jsonl")] == ["2021-12-02", "2021-12-03"]


def test_twee_weken_live_en_dan_meten(tmp_path):
    op = Opstelling(tmp_path / "live")
    assert {code for code, _ in op.dagen(2, 15)} == {0}

    gemeten = meet(op, 14, alles=True)
    verslag = live.verslag_van(gemeten)
    assert verslag["klopt"], verslag["samenvatting"]
    assert all(controle["klopt"] for controle in verslag["controles"].values())
    assert verslag["eerste"] == {"goud": "2021-12-02", "zilver": "2021-12-02", "bitcoin": "2021-12-01", "ether": "2021-12-01"}
    assert verslag["tot"] == "2021-12-14"
    # 1 tot en met 14 december: veertien dagen voor een munt, en negen beursdagen vanaf 2 december.
    assert verslag["markten"]["bitcoin"]["handelsdagen"] == verslag["markten"]["bitcoin"]["vragen"] == 14
    assert verslag["markten"]["goud"]["handelsdagen"] == verslag["markten"]["goud"]["vragen"] == 9
    assert verslag["markten"]["ether"]["koers_van_het_moment_vastgelegd"] == 14
    assert gemeten.gemist == {"goud": 0, "zilver": 0, "bitcoin": 0, "ether": 0}
    assert sum(cijfers["orders"] for cijfers in verslag["markten"].values()) > 0

    # De modelkosten tot en met de meetdag, in euro, en niets van de dagen erna.
    posten = [post for post in op.regels("kasboek-live-A1.jsonl") if post["tijd"][:10] <= "2021-12-14"]
    assert len(posten) == 5 * (14 + 14 + 9 + 9) == verslag["kosten"]["posten"] == len(gemeten.stuk.modelkosten)
    assert sum(post["dollar"] for post in posten) / 1.10 == pytest.approx(verslag["kosten"]["euro"])
    assert len(op.regels("kasboek-live-A1.jsonl")) > len(posten)

    # De lat rekent over dit ene stuk, en de samenvatting noemt alleen verschillen.
    assert verslag["lat"]["punten"] and "lat" in verslag
    assert verslag["samenvatting"].startswith("Live op papier van A1 (claude-haiku-5-5), 2021-12-01 tot en met 2021-12-14:")

    # Een tweede meting geeft letter voor letter hetzelfde, en meten schrijft niets.
    voor = bestanden(op)
    assert live.verslag_van(meet(op, 14, alles=True)) == verslag
    assert bestanden(op) == voor


def test_een_controle_van_de_opstelling_laat_geen_uitslag_zien(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.dagen(2, 4)
    verslag = live.verslag_van(meet(op, 3), met_lat=False)
    assert verslag["klopt"] and "lat" not in verslag
    assert "geen meetmoment: de lat is niet uitgerekend" in verslag["samenvatting"]
    assert not re.search(r"[+-]\d+,\d\d", verslag["samenvatting"])  # geen enkel verschil in euro


def test_de_handelaar_draait_in_zijn_eigen_proces(tmp_path):
    op = Opstelling(tmp_path / "live", apart_proces=True)
    assert {code for code, _ in op.dagen(2, 3)} == {0}
    op.run(moment(4))
    in_dit_proces = Opstelling(tmp_path / "zelfde")
    in_dit_proces.dagen(2, 3)
    in_dit_proces.run(moment(4))
    # Een eigen proces of niet: de handelaar ziet en besluit hetzelfde.
    eigen, zelfde = meet(op, 3, apart_proces=True), meet(in_dit_proces, 3)
    assert live.afdruk(eigen) == live.afdruk(zelfde)
    assert live.verslag_van(eigen, met_lat=False)["klopt"]


def test_het_besluit_wordt_uitgevoerd_tegen_de_koers_van_het_moment(tmp_path):
    op = Opstelling(tmp_path / "live", antwoord=altijd(100))
    op.run(moment(2))  # het besluit over 1 december: alles in bitcoin
    op.run(moment(3))
    op.run(moment(4))

    gemeten = meet(op, 3)
    bitcoin = next(spel for spel in gemeten.spellen if spel.markt.naam == "bitcoin")
    (koop,) = bitcoin.uitkomst.uitvoeringen
    vastgelegd = [regel for regel in op.regels("uitvoerkoers-A1.jsonl") if regel["markt"] == "bitcoin"]
    reeks = op.regels("reeks-bitcoin.jsonl")
    assert koop.prijs == vastgelegd[0]["open"]  # de koers die de run opvroeg meteen na het besluit
    assert koop.besloten_op == tekst_naar_tijd(reeks[0]["tijd"]) < tekst_naar_tijd(vastgelegd[0]["opent"])
    assert koop.prijs not in (reeks[0]["slot"], reeks[1]["slot"])  # niet het slot waarop het besluit viel, en niet het volgende
    assert live.verslag_van(gemeten, met_lat=False)["klopt"]

    # De tegenstanders handelen tegen dezelfde koersen: vasthouden koopt op hetzelfde moment tegen dezelfde prijs.
    vasthouden = gemeten.tegen[gemeten.spellen.index(bitcoin)].vasthouden
    assert vasthouden.uitvoeringen[0].prijs == koop.prijs


def test_zonder_koers_van_het_moment_geldt_het_volgende_dagslot(tmp_path):
    op = Opstelling(tmp_path / "live", antwoord=altijd(100))
    op.bronnen.zonder_nu = {"bitcoin"}
    code, tekst = op.run(moment(2))
    assert code == 0 and "bitcoin: gevraagd" in tekst and "geen koers vastgelegd" in tekst
    assert [regel["markt"] for regel in op.regels("uitvoerkoers-A1.jsonl")] == ["ether"]

    # Een latere run legt voor een besluit van eerder nooit alsnog een koers vast.
    op.bronnen.zonder_nu = set()
    op.run(moment(2, 0, 30))
    assert [regel["markt"] for regel in op.regels("uitvoerkoers-A1.jsonl")] == ["ether"]

    op.run(moment(3))
    op.run(moment(4))
    gemeten = meet(op, 3)
    bitcoin = next(spel for spel in gemeten.spellen if spel.markt.naam == "bitcoin")
    assert bitcoin.uitkomst.uitvoeringen[0].prijs == op.regels("reeks-bitcoin.jsonl")[1]["slot"]
    assert live.verslag_van(gemeten, met_lat=False)["klopt"]


def test_een_koers_van_het_moment_die_niet_kan_kloppen_wordt_niet_gebruikt(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.run(moment(2))  # eerst een gewone dag, zodat de reeks er is
    op.bronnen.anders = {"ether": 1.6}  # de bron geeft voor ether opeens zestig procent meer
    code, tekst = op.run(moment(3))
    assert code == 0 and "ether: gevraagd" in tekst and "de koers geldt als meetfout" in tekst
    assert [regel["markt"] for regel in op.regels("uitvoerkoers-A1.jsonl")] == ["bitcoin", "ether", "bitcoin"]


# ------------------------------------------------------- een run die niet of te laat draait


def test_een_dag_zonder_run_is_een_dag_zonder_besluit(tmp_path):
    op = Opstelling(tmp_path / "live", antwoord=altijd(50))
    uitkomsten = op.dagen(2, 9, sla_over={(7, 0), (7, 9)})  # op dinsdag 7 december draait er niets
    # Dat valt meteen op: de eerste run daarna is klaar, maar met een eigen exitcode. De runs erna zijn weer gewoon klaar.
    codes = [code for code, _ in uitkomsten]
    assert codes == [0] * 10 + [8] + [0] * 3
    _, melding = uitkomsten[10]
    assert "LET OP: 2 keer een dag zonder besluit vastgelegd in de laatste 2 uur (gemist of niet op tijd)" in melding
    assert "LET OP: goud heeft van de handelsdag 2021-12-07 geen koers: er draaide geen run tijdens de handel" in melding
    assert "LET OP: zilver heeft van de handelsdag 2021-12-07 geen koers: er draaide geen run tijdens de handel" in melding
    assert melding.endswith("  Klaar, maar er is een dag verloren gegaan: zoek uit waarom een run niet of niet op tijd draaide.")
    code, tekst = op.run(moment(10))
    assert code == 0 and "LET OP" not in tekst

    # De munten: de dagkaars van 6 december kwam er later bij, maar haar dag was toen voorbij.
    assert ("bitcoin", "2021-12-06", "gemist") in soorten(op) and ("ether", "2021-12-06", "gemist") in soorten(op)
    assert ("bitcoin", "2021-12-07", "gevraagd") in soorten(op)
    # De metalen: op 7 december is geen koers opgevraagd, dus die dag staat niet in de reeks.
    assert "2021-12-07" not in [rij["tijd"][:10] for rij in op.regels("reeks-goud.jsonl")]

    gemeten = meet(op, 9, alles=True)
    verslag = live.verslag_van(gemeten)
    assert verslag["klopt"], verslag["samenvatting"]
    bitcoin, goud = verslag["markten"]["bitcoin"], verslag["markten"]["goud"]
    assert (bitcoin["handelsdagen"], bitcoin["vragen"], bitcoin["gemist"], bitcoin["dagen_zonder_koers"]) == (9, 8, 1, 0)
    assert (goud["handelsdagen"], goud["vragen"], goud["gemist"], goud["dagen_zonder_koers"]) == (6, 5, 0, 1)
    assert "niet gevraagd: 1 keer omdat de run niet op tijd draaide" in verslag["samenvatting"]
    # Voor de lat is zo'n dag een besluit waarbij de herhalingen het niet eens waren.
    potjes = {potje.markt: potje for potje in gemeten.stuk.potjes}
    assert potjes["goud"].gemist == 1 and potjes["bitcoin"].gemist == 0
    assert len(potjes["bitcoin"].speler.stappen) == 9 and potjes["bitcoin"].eens == 8
    # Op de gemiste dag is niets gevraagd en niets betaald, en er is geen koers van het moment.
    gemist = next(regel for regel in op.regels("besluiten-A1.jsonl") if regel["soort"] == "gemist")
    assert gemist["besluit"]["doel"] is None and "niet op tijd" in gemist["melding"]
    assert gemist["nu"] not in [regel["stap"] for regel in op.regels("uitvoerkoers-A1.jsonl")]


def test_de_handelsdag_die_net_sloot():
    # Vrijdag 3 december 2021: de tijd voor een besluit is om 17:25 Amsterdamse tijd voorbij, dat is 16:25 UTC.
    assert live.net_gesloten(moment(3, 16, 24)) is None and live.net_gesloten(moment(3, 16, 25)) == op_dag(3)
    # De nachtrun van zaterdag ziet vrijdag nog, ook na drie nieuwe pogingen; de run van zaterdagochtend niet meer.
    assert live.net_gesloten(moment(4)) == op_dag(3) and live.net_gesloten(moment(4, 1, 15)) == op_dag(3)
    assert live.net_gesloten(moment(4, 4, 26)) is None and live.net_gesloten(moment(4, 9, 10)) is None
    # Na een weekend of een feestdag valt er 's nachts niets te melden: maandag, en de zaterdag na Goede Vrijdag.
    assert live.net_gesloten(moment(6)) is None and live.net_gesloten(moment(3, maand=4)) is None
    # Een halve dag sluit om 14:00, en in de zomer ligt de sluiting een uur vroeger op de klok van UTC.
    assert live.net_gesloten(moment(24, 12, 59)) is None and live.net_gesloten(moment(24, 13, 0)) == op_dag(24)
    assert live.net_gesloten(moment(25)) == op_dag(24)
    assert live.net_gesloten(moment(15, 1, 15, maand=6)) == date(2021, 6, 14)
    assert live.net_gesloten(moment(14, 15, 24, maand=6)) is None and live.net_gesloten(moment(14, 15, 25, maand=6)) == date(2021, 6, 14)


def test_een_dag_zonder_koers_wordt_niet_gemeld_voor_live_begon_of_na_het_laatste_meetmoment(tmp_path):
    op = Opstelling(tmp_path / "live")
    # Alleen de nachtruns draaien: de metalen krijgen nooit een koers, maar live is er voor hen ook niet begonnen.
    for dag in (2, 3, 4):
        code, tekst = op.run(moment(dag))
        assert code == 0 and "LET OP" not in tekst
    # Begint live voor de metalen op maandag en draait er dinsdag overdag niets, dan meldt de nachtrun van woensdag dat.
    op.run(moment(6, 9, 10))
    assert op.run(moment(7))[0] == 0
    code, tekst = op.run(moment(8))
    assert code == 8 and tekst.count("geen koers: er draaide geen run tijdens de handel") == 2
    assert "keer een dag zonder besluit vastgelegd" not in tekst  # de munten zijn elke dag gevraagd
    # Na het laatste meetmoment stelt de run geen vragen meer en valt er dus ook niets te missen.
    op.einde = {"A1": op_dag(8)}
    op.run(moment(8, 9, 10))
    assert op.run(moment(9))[0] == 0  # de laatste dag van de munten
    code, tekst = op.run(moment(10))  # donderdag 9 december draaide er overdag niets
    assert code == 0 and "LET OP" not in tekst


def test_een_late_run_haalt_in_wat_nog_kan(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.dagen(2, 2)
    code, tekst = op.run(moment(3, 9, 10))  # de run van 00:07 draaide niet; de dag van het besluit loopt nog
    assert code == 0 and "bitcoin: gevraagd" in tekst and "goud: gevraagd" in tekst
    assert ("bitcoin", "2021-12-02", "gevraagd") in soorten(op)
    bitcoin = [regel for regel in op.regels("uitvoerkoers-A1.jsonl") if regel["markt"] == "bitcoin"]
    assert bitcoin[-1]["opent"].startswith("2021-12-03T09:10:")  # uitgevoerd tegen de koers van het late moment


def test_na_het_laatste_meetmoment_vraagt_de_run_niets_meer(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.einde = {"A1": op_dag(3)}
    op.dagen(2, 4)
    gesteld, eerst = op.modellen["A1"].gesteld, bestanden(op)
    code, tekst = op.run(moment(5))
    assert code == 0 and "bitcoin: nu niet aan de beurt" in tekst
    code, _ = op.run(moment(6, 9, 10))
    assert code == 0 and op.modellen["A1"].gesteld == gesteld
    assert max(dag for _, dag, _ in soorten(op)) == "2021-12-03"
    na = bestanden(op)
    assert {naam: inhoud for naam, inhoud in na.items() if not naam.startswith("reeks-")} == {
        naam: inhoud for naam, inhoud in eerst.items() if not naam.startswith("reeks-")
    }
    assert live.verslag_van(meet(op, 3), met_lat=False)["klopt"]


# --------------------------------------------------------------- een run die omvalt


def test_live_begint_niet_voor_de_aangemelde_eerste_dag(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.begin = {"A1": op_dag(3)}
    # De runs van 2 december en de nachtrun van 3 december gaan over dagen vóór de aangemelde eerste dag.
    for tijd in (moment(2), moment(2, 9, 10), moment(3)):
        code, tekst = op.run(tijd)
        assert code == 0 and "A1: live is nog voor geen enkele markt begonnen en er is nu niets te vragen" in tekst
    assert soorten(op) == [] and op.modellen["A1"].gesteld == 0 and op.gemaakt == 0
    # De koersen van die dagen staan wel in de reeks: ze zijn voorgeschiedenis in het dossier.
    assert len(op.regels("reeks-bitcoin.jsonl")) == 2 and len(op.regels("reeks-goud.jsonl")) == 1

    code, tekst = op.run(moment(3, 9, 10))  # de beursdag van 3 december: de eerste dag die mag
    assert code == 0 and soorten(op) == [
        ("goud", "2021-12-03", "begin"),
        ("goud", "2021-12-03", "gevraagd"),
        ("zilver", "2021-12-03", "begin"),
        ("zilver", "2021-12-03", "gevraagd"),
    ]
    op.run(moment(4))  # de dagkaars van 3 december
    assert soorten(op, markt="bitcoin") == [("bitcoin", "2021-12-03", "begin"), ("bitcoin", "2021-12-03", "gevraagd")]
    op.dagen(5, 6)
    op.run(moment(7))
    gemeten = meet(op, 6)
    assert gemeten.eerste == {markt: op_dag(3) for markt in ("goud", "zilver", "bitcoin", "ether")}
    assert live.verslag_van(gemeten, met_lat=False)["klopt"]


def laat_omvallen_bij_het_besluit(monkeypatch):
    """De run valt om nadat het antwoord in het boek staat en vóór het besluit in het besluitenboek staat."""
    echt = live.Besluitenboek.schrijf

    def schrijf(boek, regel):
        if regel["soort"] != live.BEGIN:
            raise Stroomuitval("de stroom valt uit")
        echt(boek, regel)

    monkeypatch.setattr(live.Besluitenboek, "schrijf", schrijf)


def test_omgevallen_na_het_antwoord_en_dezelfde_dag_verder(tmp_path, monkeypatch):
    op = Opstelling(tmp_path / "live")
    op.run(moment(2))
    with monkeypatch.context() as tijdelijk:
        laat_omvallen_bij_het_besluit(tijdelijk)
        with pytest.raises(Stroomuitval):
            op.run(moment(3))
    assert len(op.regels("boek-live-A1.jsonl")) == 3 and ("bitcoin", "2021-12-02", "gevraagd") not in soorten(op)
    assert not (op.staat / live.SLOT).exists()

    gesteld = op.modellen["A1"].gesteld
    code, tekst = op.run(moment(3, 0, 20))
    # Het antwoord staat er al en de dag loopt nog: het besluit wordt nu vastgelegd, zonder de vraag opnieuw te stellen.
    assert code == 0 and ("bitcoin", "2021-12-02", "gevraagd") in soorten(op)
    assert op.modellen["A1"].gesteld == gesteld + 1  # alleen ether, dat nog niet aan de beurt was geweest
    op.run(moment(4))
    verslag = live.verslag_van(meet(op, 3), met_lat=False)
    assert verslag["klopt"], verslag["samenvatting"]


def test_omgevallen_na_het_antwoord_en_pas_de_volgende_dag_verder(tmp_path, monkeypatch):
    op = Opstelling(tmp_path / "live", antwoord=altijd(100))
    op.run(moment(2))
    with monkeypatch.context() as tijdelijk:
        laat_omvallen_bij_het_besluit(tijdelijk)
        with pytest.raises(Stroomuitval):
            op.run(moment(3))

    gesteld = op.modellen["A1"].gesteld
    code, tekst = op.run(moment(4))
    assert code == 8 and "niet op tijd vastgelegd en telt niet" in tekst
    assert "LET OP: 2 keer een dag zonder besluit vastgelegd in de laatste 2 uur (gemist of niet op tijd)" in tekst
    # Het antwoord op de vraag van 2 december bestaat, maar het besluit lag niet vast toen de dag voorbij was.
    assert ("bitcoin", "2021-12-02", "verlopen") in soorten(op) and ("ether", "2021-12-02", "gemist") in soorten(op)
    assert op.modellen["A1"].gesteld == gesteld + 2  # alleen de twee vragen van de nieuwe dag
    verlopen = next(regel for regel in op.regels("besluiten-A1.jsonl") if regel["soort"] == "verlopen")
    assert verlopen["besluit"]["doel"] is None

    op.run(moment(5))
    gemeten = meet(op, 4)
    verslag = live.verslag_van(gemeten, met_lat=False)
    assert verslag["klopt"], verslag["samenvatting"]
    bitcoin = verslag["markten"]["bitcoin"]
    assert (bitcoin["vragen"], bitcoin["niet_op_tijd_vastgelegd"], bitcoin["gemist"]) == (3, 1, 0)
    # De kosten van het antwoord dat niet telt, blijven geboekt.
    assert verslag["kosten"]["posten"] == 5 * (4 + 3)
    assert "1 keer niet op tijd vastgelegd" in verslag["samenvatting"]


def test_omgevallen_tijdens_de_vraag(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.run(moment(2))
    op.modellen["A1"].breek_af = Stroomuitval
    with pytest.raises(Stroomuitval):
        op.run(moment(3))
    merkteken = op.staat / "boek-live-A1.jsonl.onderweg"
    assert merkteken.exists() and len(op.regels("boek-live-A1.jsonl")) == 2
    posten = len(op.regels("kasboek-live-A1.jsonl"))

    op.modellen["A1"].breek_af = None
    gesteld = op.modellen["A1"].gesteld
    code, tekst = op.run(moment(3, 0, 20))
    assert code == 0 and "een eerdere run brak af tijdens de vraag van 2021-12-02 voor bitcoin" in tekst
    assert not merkteken.exists()
    # De afgebroken vraag is niet opnieuw gesteld: vijf keer geen antwoord, en het hoogste bedrag geboekt.
    assert op.modellen["A1"].gesteld == gesteld + 1  # alleen ether
    afgebroken = op.regels("boek-live-A1.jsonl")[2]
    assert [antwoord["opmerking"] for antwoord in afgebroken["antwoorden"]] == [naspelen.AFGEBROKEN] * 5
    assert afgebroken["dollar"] == pytest.approx(afgebroken["hoogstens_dollar"])
    assert len(op.regels("kasboek-live-A1.jsonl")) == posten + 10
    assert ("bitcoin", "2021-12-02", "gevraagd") in soorten(op)

    op.run(moment(4))
    verslag = live.verslag_van(meet(op, 3), met_lat=False)
    assert verslag["klopt"], verslag["samenvatting"]
    assert verslag["markten"]["bitcoin"]["afgebroken_tijdens_de_vraag"] == 1
    assert "1 keer brak een run af terwijl de vraag bij het model lag" in verslag["samenvatting"]


def test_omgevallen_tijdens_de_allereerste_vraag(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.modellen["A1"].breek_af = Stroomuitval
    with pytest.raises(Stroomuitval):
        op.run(moment(2))
    # Live is begonnen: dat lag vast vóór de vraag uitging.
    assert soorten(op) == [("bitcoin", "2021-12-01", "begin")] and len(op.regels("getuige.jsonl")) == 1

    op.modellen["A1"].breek_af = None
    code, _ = op.run(moment(3))  # pas een dag later
    assert code == 0
    assert soorten(op, markt="bitcoin") == [
        ("bitcoin", "2021-12-01", "begin"),
        ("bitcoin", "2021-12-01", "gevraagd"),  # de afgebroken vraag: gesteld, zonder antwoord
        ("bitcoin", "2021-12-02", "gevraagd"),
    ]
    # Ether was op 1 december nog niet aan de beurt geweest: daar begint live een dag later.
    assert soorten(op, markt="ether") == [("ether", "2021-12-02", "begin"), ("ether", "2021-12-02", "gevraagd")]
    op.run(moment(4))
    verslag = live.verslag_van(meet(op, 3), met_lat=False)
    assert verslag["klopt"], verslag["samenvatting"]
    assert verslag["eerste"]["bitcoin"] == "2021-12-01" and verslag["eerste"]["ether"] == "2021-12-02"


def test_een_afgebroken_vraag_gaat_voor_ook_als_een_andere_markt_eerder_op_de_klok_staat(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.dagen(2, 2)
    # Op 3 december is Kraken onbereikbaar, en de run van 10:10 valt om tijdens de vraag over goud.
    op.bronnen.stuk = {"bitcoin", "ether"}
    op.modellen["A1"].breek_af = Stroomuitval
    with pytest.raises(Stroomuitval):
        op.run(moment(3, 9, 10))
    assert (op.staat / "boek-live-A1.jsonl.onderweg").exists()

    # Kraken is terug. De dagkaars van 2 december staat op de klok vóór het dagslot van goud, en haar vraag is nieuw.
    op.bronnen.stuk, op.modellen["A1"].breek_af = set(), None
    code, tekst = op.run(moment(3, 9, 30))
    assert code == 0, tekst
    assert "een eerdere run brak af tijdens de vraag van 2021-12-03 voor goud" in tekst
    assert ("goud", "2021-12-03", "gevraagd") in soorten(op) and ("bitcoin", "2021-12-02", "gevraagd") in soorten(op)
    assert not (op.staat / "boek-live-A1.jsonl.onderweg").exists()
    op.run(moment(4))
    op.run(moment(4, 9, 10))
    verslag = live.verslag_van(meet(op, 3), met_lat=False)
    assert verslag["klopt"], verslag["samenvatting"]
    assert verslag["markten"]["goud"]["afgebroken_tijdens_de_vraag"] == 1


def test_omgevallen_tussen_het_besluitenboek_en_de_getuige(tmp_path, monkeypatch):
    op = Opstelling(tmp_path / "live")
    op.run(moment(2))
    echt = live.Getuige.schrijf

    def schrijf(getuige, deelnemer, regel, tijd):
        if regel["soort"] == live.GEVRAAGD:
            raise Stroomuitval("de stroom valt uit")
        echt(getuige, deelnemer, regel, tijd)

    with monkeypatch.context() as tijdelijk:
        tijdelijk.setattr(live.Getuige, "schrijf", schrijf)
        with pytest.raises(Stroomuitval):
            op.run(moment(3))
    assert len(op.regels("besluiten-A1.jsonl")) == len(op.regels("getuige.jsonl")) + 1

    code, tekst = op.run(moment(3, 0, 20))
    assert code == 0 and "1 regel van het besluitenboek alsnog in de getuige gezet" in tekst
    assert len(op.regels("besluiten-A1.jsonl")) == len(op.regels("getuige.jsonl"))
    op.run(moment(4))
    # De regel staat er nu in, maar te laat: zijn tijdstip is niet te bewijzen, en dat blijft zichtbaar.
    verslag = live.verslag_van(meet(op, 3), met_lat=False)
    getuige = verslag["controles"]["de_getuige_kent_elke_regel_van_het_besluitenboek"]
    assert not getuige["klopt"] and "kwam pas later in de getuige" in getuige["problemen"][0]
    assert [naam for naam, controle in verslag["controles"].items() if not controle["klopt"]] == [
        "de_getuige_kent_elke_regel_van_het_besluitenboek"
    ]


# ---------------------------------------------------------------- plafond en storing


def eerste_vragen(tmp_path) -> list[dict]:
    """De verslagen van de eerste twee vragen (bitcoin en ether op 1 december), om een plafond op maat te kiezen."""
    proef = Opstelling(tmp_path / "proef")
    proef.run(moment(2))
    return proef.regels("boek-live-A1.jsonl")


def test_het_maandplafond_houdt_een_vraag_tegen_en_de_positie_blijft_staan(tmp_path):
    bitcoin, ether = eerste_vragen(tmp_path)
    hoogstens = max(bitcoin["hoogstens_dollar"], ether["hoogstens_dollar"])
    # Genoeg voor de twee vragen van 1 december, en daarna voor geen enkele meer in december.
    krap = replace(A1, maandplafond=hoogstens + bitcoin["dollar"] + 1e-6)
    op = Opstelling(tmp_path / "live", [krap])
    assert op.run(moment(2))[0] == 0 and op.modellen["A1"].gesteld == 2

    code, tekst = op.run(moment(2, 9, 10))
    assert code == 0 and "goud: het maandplafond hield de eerste vraag tegen: live is hier nog niet begonnen" in tekst
    assert soorten(op, markt="goud") == []  # niets vastgelegd: live is voor goud niet begonnen
    assert code == 0 and "Klaar." in tekst  # opnieuw draaien helpt niet: het plafond gaat pas volgende maand open

    code, tekst = op.run(moment(3))
    assert code == 0 and "bitcoin: niet gevraagd: het maandplafond is bereikt; vastgelegd; koers van het moment vastgelegd" in tekst
    assert ("bitcoin", "2021-12-02", "maand") in soorten(op)
    assert op.modellen["A1"].gesteld == 2
    tegengehouden = op.regels("besluiten-A1.jsonl")[-1]
    assert tegengehouden["besluit"]["doel"] is None and "het maandplafond houdt haar tegen" in tegengehouden["melding"]

    # Een latere run komt bij de tegengehouden dag op hetzelfde uit, ook al staat er inmiddels meer in het kasboek.
    op.run(moment(4))
    op.run(moment(5))
    verslag = live.verslag_van(meet(op, 4, krap), met_lat=False)
    assert verslag["klopt"], verslag["samenvatting"]
    assert verslag["markten"]["bitcoin"]["niet_gevraagd_door_het_maandplafond"] == 3
    assert verslag["markten"]["bitcoin"]["koers_van_het_moment_vastgelegd"] == 4
    assert "3 keer door het maandplafond" in verslag["samenvatting"]


def test_het_naspelen_van_dezelfde_maand_telt_mee_voor_het_maandplafond(tmp_path):
    # Het naspelen heeft in december al het hele maandplafond gebruikt.
    uit = tmp_path / "naspelen"
    uit.mkdir()
    post = {"tijd": "2021-12-01T12:00:00Z", "speler": "A1-naspelen", "model": A1.model, "waarvoor": "nagespeeld",
            "verbruik": {}, "dollar": A1.maandplafond}
    naspelen.paden(uit, naspelen.ARENA, "A1")["kasboek"].write_bytes(vaste_json(post) + b"\n")

    op = Opstelling(tmp_path / "live")
    op.naspelen_uit = {"A1": uit}
    code, tekst = op.run(moment(2))
    assert code == 0 and "bitcoin: het maandplafond hield de eerste vraag tegen" in tekst
    assert op.modellen["A1"].gesteld == 0 and soorten(op) == []
    assert naspelen.paden(uit, naspelen.ARENA, "A1")["kasboek"].read_bytes() == vaste_json(post) + b"\n"  # alleen gelezen

    # Zonder het kasboek van het naspelen was de vraag gewoon gesteld.
    zonder = Opstelling(tmp_path / "zonder")
    zonder.run(moment(2))
    assert zonder.modellen["A1"].gesteld == 2


def test_na_een_storing_bij_het_model_stelt_de_run_geen_nieuwe_vraag_meer(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.modellen["A1"].storing = True
    code, tekst = op.run(moment(2))
    assert code == 1 and "gestopt vóór het eind" in tekst and "later opnieuw draaien kan helpen" in tekst
    assert "bitcoin: gevraagd, 0 van de 5 herhalingen kregen een antwoord" in tekst
    assert "ether: de vraag van vandaag staat nog open" in tekst
    assert op.modellen["A1"].gesteld == 1 and soorten(op, markt="ether") == []

    op.modellen["A1"].storing = False
    code, tekst = op.run(moment(2, 0, 17))
    assert code == 0 and "ether: gevraagd, 5 van de 5" in tekst
    assert op.modellen["A1"].gesteld == 2  # de vraag over bitcoin is één keer gesteld: geen antwoord blijft geen antwoord
    op.run(moment(3))
    verslag = live.verslag_van(meet(op, 2), met_lat=False)
    assert verslag["klopt"], verslag["samenvatting"]
    storing = op.regels("boek-live-A1.jsonl")[0]
    assert [antwoord["opmerking"] for antwoord in storing["antwoorden"]] == ["geen antwoord: APIConnectionError"] * 5
    assert verslag["markten"]["bitcoin"]["geen_antwoord"] >= 5 and verslag["markten"]["bitcoin"]["vragen"] == 2


def test_een_fout_in_de_opzet_stopt_de_run_en_de_vraag_wordt_later_alsnog_gesteld(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.modellen["A1"].breek_af = PermissionError  # zoals een verkeerde sleutel: een gewone fout, de API nam de vraag niet aan
    code, tekst = op.run(moment(2))
    assert code == 5 and "A1: gestopt door een fout in de opzet (PermissionError): de stroom valt uit" in tekst
    assert "Niet klaar" in tekst
    assert not (op.staat / "boek-live-A1.jsonl.onderweg").exists() and not (op.staat / live.SLOT).exists()
    assert soorten(op) == [("bitcoin", "2021-12-01", "begin")]

    op.modellen["A1"].breek_af = None
    code, tekst = op.run(moment(2, 0, 30))
    assert code == 0 and "bitcoin: gevraagd, 5 van de 5" in tekst
    assert soorten(op, markt="bitcoin") == [("bitcoin", "2021-12-01", "begin"), ("bitcoin", "2021-12-01", "gevraagd")]


# --------------------------------------------------------------- haperende bronnen


def test_kraken_onbereikbaar_dan_blijft_de_reeks_zoals_ze_was(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.bronnen.stuk = {"bitcoin"}
    code, tekst = op.run(moment(2))
    assert code == 1 and "bitcoin: geen nieuwe koers (de bron was niet te bereiken (nep))" in tekst
    assert op.regels("reeks-bitcoin.jsonl") == [] and ("ether", "2021-12-01", "gevraagd") in soorten(op)

    op.bronnen.stuk = set()
    code, tekst = op.run(moment(2, 0, 17))
    assert code == 0 and ("bitcoin", "2021-12-01", "gevraagd") in soorten(op)


@pytest.mark.parametrize(
    "bewerk, melding",
    [
        (lambda kaarsen: kaarsen[:-1], "de dagkaars van gisteren ligt bij Kraken nog niet vast"),
        (lambda kaarsen: kaarsen[:-2] + kaarsen[-1:], "in de dagkaarsen van Kraken ontbreekt een dag"),
        (lambda kaarsen: kaarsen[-1:], "de dagkaarsen van Kraken sluiten niet aan op de reeks"),
        (
            lambda kaarsen: kaarsen[:-3] + [replace(kaarsen[-3], slot=kaarsen[-3].slot * 1.001)] + kaarsen[-2:],
            "Kraken geeft voor de laatste dag van de reeks een ander slot dan in de reeks staat",
        ),
    ],
)
def test_dagkaarsen_die_niet_aansluiten_komen_niet_in_de_reeks(tmp_path, bewerk, melding):
    op = Opstelling(tmp_path / "live")
    op.run(moment(2))
    echt = op.bronnen.kaarsen
    op.bronnen.kaarsen = lambda markt: bewerk(echt(markt))
    # Twee dagen later: de reeks loopt twee dagkaarsen achter.
    code, tekst = op.run(moment(4))
    assert code == 1 and f"bitcoin: geen nieuwe koers ({melding})" in tekst
    assert len(op.regels("reeks-bitcoin.jsonl")) == 1

    op.bronnen.kaarsen = echt
    code, tekst = op.run(moment(4, 0, 17))
    assert code == 8 and "bitcoin: 2 nieuwe koersen in de reeks" in tekst
    assert ("bitcoin", "2021-12-02", "gemist") in soorten(op) and ("bitcoin", "2021-12-03", "gevraagd") in soorten(op)
    # Een nieuwe poging van dezelfde run meldt de verloren dag nog; de volgende vaste run niet meer.
    assert op.run(moment(4, 1, 20))[0] == 8 and op.run(moment(4, 9, 10))[0] == 0


def test_een_dagslot_van_de_oefenrekening_dat_niet_kan_kloppen_komt_niet_in_de_reeks(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.bronnen.anders = {"goud": 0.4}
    code, tekst = op.run(moment(2, 9, 10))
    assert code == 1 and "goud: geen nieuwe koers (de koers van de oefenrekening wijkt meer dan 50 procent af" in tekst
    assert op.regels("reeks-goud.jsonl") == [] and len(op.regels("reeks-zilver.jsonl")) == 1

    op.bronnen.anders = {}
    op.bronnen.zonder_nu = {"goud"}
    code, tekst = op.run(moment(2, 9, 20))
    assert code == 1 and "goud: geen nieuwe koers (de bron was niet te bereiken (nep))" in tekst

    op.bronnen.zonder_nu = set()
    code, tekst = op.run(moment(2, 9, 30))  # een latere run op dezelfde dag haalt het in
    assert code == 0 and op.regels("reeks-goud.jsonl")[0]["tijd"].startswith("2021-12-02T09:30:")
    assert ("goud", "2021-12-02", "gevraagd") in soorten(op)


def test_een_antwoord_van_de_oefenrekening_na_het_sluiten_telt_niet(tmp_path):
    op = Opstelling(tmp_path / "live")
    echt = op.bronnen.nu

    def traag(markten):
        meting = echt(markten)
        return replace(meting, tijd=meting.tijd + timedelta(hours=9))  # het antwoord komt pas 's avonds binnen

    op.bronnen.nu = traag
    code, tekst = op.run(moment(2, 9, 10))
    assert code == 1 and "het antwoord van de oefenrekening kwam pas na het sluiten van de beurs" in tekst
    assert op.regels("reeks-goud.jsonl") == []


# ------------------------------------------------------- wie achteraf iets verandert


def test_wie_aan_de_reeks_zit_valt_door_de_mand(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.dagen(2, 3)
    herschrijf(op, "reeks-bitcoin.jsonl", 0, lambda rij: rij.update(slot=rij["slot"] * 1.01))
    code, tekst = op.run(moment(4))
    assert code == 4 and "A1: KLOPT NIET" in tekst and "voor bitcoin" in tekst and "Niet klaar" in tekst
    assert not (op.staat / live.SLOT).exists()
    with pytest.raises(live.LiveFout, match="bitcoin"):
        meet(op, 2)


def test_wie_aan_een_koers_van_het_moment_zit_valt_door_de_mand(tmp_path):
    op = Opstelling(tmp_path / "live", antwoord=altijd(100))
    op.dagen(2, 3)
    herschrijf(op, "uitvoerkoers-A1.jsonl", 0, lambda koers: koers.update(open=koers["open"] * 0.9))
    code, tekst = op.run(moment(4))
    # De koop van 2 december komt nu op een andere prijs uit, en daarmee het dossier van de dag erna.
    assert code == 4 and "KLOPT NIET" in tekst


def test_wie_aan_het_besluitenboek_zit_valt_door_de_mand(tmp_path):
    op = Opstelling(tmp_path / "live", antwoord=altijd(50))
    op.dagen(2, 3)

    def ander_besluit(regel):
        regel["besluit"] = {**regel["besluit"], "doel": {"bitcoin": 1.0}}

    herschrijf(op, "besluiten-A1.jsonl", 1, ander_besluit)
    code, tekst = op.run(moment(4))
    assert code == 4 and "komt nu anders uit dan in het besluitenboek staat (besluit)" in tekst


def test_een_later_tijdstip_in_het_besluitenboek_valt_op_bij_het_meten(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.dagen(2, 3)
    herschrijf(op, "besluiten-A1.jsonl", 1, lambda regel: regel.update(vastgelegd="2021-12-02T00:07:59Z"))
    code, tekst = op.run(moment(4))
    # De run zelf gaat door, en zet de veranderde regel in de getuige. De oude vingerafdruk blijft daar staan.
    assert code == 0 and "alsnog in de getuige gezet" in tekst
    verslag = live.verslag_van(meet(op, 3), met_lat=False)
    getuige = verslag["controles"]["de_getuige_kent_elke_regel_van_het_besluitenboek"]
    assert not verslag["klopt"] and not getuige["klopt"]
    assert any("kwam pas later in de getuige" in probleem for probleem in getuige["problemen"])
    assert any("de getuige kent 1 regel die niet in het besluitenboek staat" in probleem for probleem in getuige["problemen"])


def test_wie_aan_de_getuige_zit_valt_door_de_mand(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.dagen(2, 3)
    herschrijf(op, "getuige.jsonl", 2, lambda regel: regel.update(tijd="2021-12-01T00:00:00Z"))
    with pytest.raises(live.LiveFout, match="achteraf veranderd"):
        live.Getuige(op.staat / live.GETUIGE)
    code, tekst = op.run(moment(4))
    assert code == 4 and "regel 3 van de getuige is achteraf veranderd" in tekst


def test_een_besluit_dat_te_laat_is_vastgelegd_valt_op_bij_het_meten(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.dagen(2, 4)
    gemeten = meet(op, 3)
    assert live.controleer_vastleggen(gemeten) == []
    regel = gemeten.besluiten.stap("bitcoin", "2021-12-03T00:00:00Z")
    regel["vastgelegd"] = "2021-12-04T00:00:01Z"  # toen was de volgende dagkaars er al
    assert live.controleer_vastleggen(gemeten) == [
        "bitcoin, 2021-12-02: het besluit is pas vastgelegd toen de volgende koers er al was",
        "bitcoin, 2021-12-02: de koers van het moment is niet ná het besluit vastgelegd",
    ]
    regel["vastgelegd"] = "2021-12-02T23:59:59Z"
    assert "bitcoin, 2021-12-02: vastgelegd vóór het slot van de dag" in live.controleer_vastleggen(gemeten)


def test_een_run_die_niet_bij_is_laat_zich_niet_meten(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.dagen(2, 3)
    with pytest.raises(live.LiveFout, match="de reeks van bitcoin loopt niet tot en met 2021-12-03"):
        meet(op, 3)
    op.run(moment(4), deelnemers=[])  # de reeks loopt door, maar voor A1 is er niets vastgelegd
    with pytest.raises(live.LiveFout, match="het besluitenboek is niet bij.*draai eerst de dagelijkse run"):
        meet(op, 3)
    with pytest.raises(live.LiveFout, match="live is voor goud op 2021-11-30 nog niet begonnen"):
        live.meet(op.markten, A1, op.staat, tot=KNIP, eurusd=eurusd(), apart_proces=False)
    with pytest.raises(live.LiveFout, match="voor geen enkele markt begonnen"):
        live.meet(op.markten, A1, op.staat, tot=KNIP, eurusd=eurusd(), apart_proces=False, onvolledig=True)


def test_de_lat_rekent_alleen_als_live_voor_elke_markt_begonnen_is(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.run(moment(2))
    op.run(moment(3))
    with pytest.raises(live.LiveFout, match="live is voor goud op 2021-12-01 nog niet begonnen"):
        meet(op, 1, alles=True)
    gemeten = meet(op, 1)  # een controle van de opstelling mag wel
    assert gemeten.niet_begonnen == ("goud", "zilver")
    verslag = live.verslag_van(gemeten, met_lat=False)
    assert verslag["klopt"] and "goud: live is hier op 2021-12-01 nog niet begonnen" in verslag["samenvatting"]
    with pytest.raises(live.LiveFout, match="de lat rekent over alle markten"):
        live.verslag_van(gemeten)


# ------------------------------------------------------------------------- het slot


def test_twee_runs_tegelijk_kan_niet(tmp_path):
    op = Opstelling(tmp_path / "live")
    op.staat.mkdir()
    slot = op.staat / live.SLOT
    slot.write_bytes(vaste_json({"sinds": "2021-12-01T23:30:00Z", "pid": 1}) + b"\n")
    code, tekst = op.run(moment(2))
    assert code == 6 and "niet gedraaid: er draait al een run sinds 2021-12-01T23:30:00Z" in tekst
    assert slot.exists() and op.modellen["A1"].gesteld == 0

    # Een slot van uren oud is van een run die is afgebroken: dat wordt overgenomen.
    slot.write_bytes(vaste_json({"sinds": "2021-12-01T18:00:00Z", "pid": 1}) + b"\n")
    code, _ = op.run(moment(2, 0, 10))
    assert code == 0 and not slot.exists() and op.modellen["A1"].gesteld == 2


# ------------------------------------------------------------------ twee deelnemers


def test_twee_deelnemers_delen_de_reeks_en_hebben_elk_hun_eigen_boeken(tmp_path):
    op = Opstelling(tmp_path / "live", [A1, A2])
    op.dagen(2, 3, sla_over=set())
    for uur, minuut in ((0, 7), (9, 10)):
        op.run(moment(2, uur, minuut) + timedelta(days=2))
    reeks = bestanden(op)["reeks-bitcoin.jsonl"]
    assert soorten(op, "A1") == soorten(op, "A2")
    assert len(op.regels("getuige.jsonl")) == len(op.regels("besluiten-A1.jsonl")) + len(op.regels("besluiten-A2.jsonl"))
    assert {post["model"] for post in op.regels("kasboek-live-A2.jsonl")} == {A2.model}
    assert reeks.count(b"\n") == 3  # één reeks voor allebei

    op.run(moment(5))
    for deelnemer in (A1, A2):
        verslag = live.verslag_van(meet(op, 4, deelnemer), met_lat=False)
        assert verslag["klopt"], verslag["samenvatting"]
    # Het nepmodel antwoordt voor allebei hetzelfde: dan zijn ook de besluiten gelijk, elk tegen zijn eigen koersen.
    eerste, tweede = meet(op, 4, A1), meet(op, 4, A2)
    assert [stap["besluit"] for spel in eerste.spellen for stap in spel.uitkomst.stappen] == [
        stap["besluit"] for spel in tweede.spellen for stap in spel.uitkomst.stappen
    ]


def test_wat_bij_de_ene_deelnemer_misgaat_houdt_de_andere_niet_tegen(tmp_path):
    op = Opstelling(tmp_path / "live", [A1, A2])
    op.dagen(2, 3)

    def ander_besluit(regel):
        regel["besluit"] = {**regel["besluit"], "doel": {"bitcoin": 1.0}}

    herschrijf(op, "besluiten-A1.jsonl", 1, ander_besluit)
    voor = len(op.regels("besluiten-A1.jsonl"))
    code, tekst = op.run(moment(4))
    assert code == 4 and "A1: KLOPT NIET: de stap van 2021-12-01 voor bitcoin komt nu anders uit" in tekst
    assert "Niet klaar: zoek eerst uit wat hierboven staat." in tekst and "Klaar." not in tekst.replace("Niet klaar", "")
    # A1 staat stil; A2 heeft zijn besluiten van vandaag gewoon vastgelegd.
    assert len(op.regels("besluiten-A1.jsonl")) == voor
    assert "A2 (claude-fable-5-2):" in tekst and "bitcoin: gevraagd, 5 van de 5" in tekst
    assert ("bitcoin", "2021-12-03", "gevraagd") in soorten(op, "A2") and ("ether", "2021-12-03", "gevraagd") in soorten(op, "A2")

    # Hetzelfde bij een fout in de opzet van één deelnemer, zoals een model dat niet bestaat.
    op.modellen["A2"].breek_af = PermissionError
    code, tekst = op.run(moment(5))
    assert code == 4 and "A2: gestopt door een fout in de opzet (PermissionError)" in tekst and "A1: KLOPT NIET" in tekst
    assert ("bitcoin", "2021-12-04", "gevraagd") not in soorten(op, "A2")
    op.modellen["A2"].breek_af = None
    code, tekst = op.run(moment(5, 0, 30))
    assert code == 4 and "A1: KLOPT NIET" in tekst and "A2 (claude-fable-5-2):" in tekst
    assert ("bitcoin", "2021-12-04", "gevraagd") in soorten(op, "A2") and ("ether", "2021-12-04", "gevraagd") in soorten(op, "A2")
    verslag = live.verslag_van(meet(op, 4, A2), met_lat=False)
    assert verslag["klopt"], verslag["samenvatting"]


def test_een_deelnemer_die_later_begint_krijgt_de_dagen_ervoor_als_verleden(tmp_path):
    op = Opstelling(tmp_path / "live", [A1, A2])
    for dag in (2, 3):
        for uur, minuut in ((0, 7), (9, 10)):
            op.run(moment(dag, uur, minuut), deelnemers=[A1])
    op.dagen(4, 6)
    op.run(moment(7))
    assert soorten(op, "A2")[0] == ("bitcoin", "2021-12-03", "begin")
    assert soorten(op, "A2", "goud")[0] == ("goud", "2021-12-06", "begin")  # 4 en 5 december zijn weekend
    a1, a2 = meet(op, 6, A1), meet(op, 6, A2)
    assert a2.eerste == {"goud": op_dag(6), "zilver": op_dag(6), "bitcoin": op_dag(3), "ether": op_dag(3)}
    assert live.verslag_van(a1, met_lat=False)["klopt"] and live.verslag_van(a2, met_lat=False)["klopt"]
    # Allebei zien dezelfde reeks. Het dossier van A2 op zijn eerste dag bevat de dagsloten van de dagen ervoor.
    bitcoin_a1 = next(spel for spel in a1.spellen if spel.markt.naam == "bitcoin")
    bitcoin_a2 = next(spel for spel in a2.spellen if spel.markt.naam == "bitcoin")
    assert [koers.slot for koers in bitcoin_a1.markt.koersen] == [koers.slot for koers in bitcoin_a2.markt.koersen]
    assert len(bitcoin_a2.uitkomst.stappen) == len(bitcoin_a1.uitkomst.stappen) - 2


# ------------------------------------------------------------- naspelen en live samen


def test_de_lat_telt_het_naspelen_en_live_bij_elkaar_op(tmp_path):
    # Eerst het naspelen tot en met de laatste dag van de vastgelegde koersen, dan live vanaf de dag erna.
    nagespeeld = speel(A1, tmp_path / "naspelen", laatste=KNIP)
    op = Opstelling(tmp_path / "live")
    op.naspelen_uit = {"A1": tmp_path / "naspelen"}
    op.dagen(2, 9)
    op.run(moment(10))

    gemeten = meet(op, 9, naspelen_uit=tmp_path / "naspelen", alles=True)
    verslag = live.verslag_van(gemeten, nagespeeld.stuk)
    assert verslag["klopt"], verslag["samenvatting"]
    samen, alleen_live = verslag["lat"], lat.lat([gemeten.stuk])
    # Elk stuk begint met volle potjes; de lat telt de besluiten van beide stukken.
    assert samen["stukken"] == ["naspelen", "live"] and alleen_live["stukken"] == ["live"]
    assert samen["punten"]["6_honderd_besluiten_per_markt"]["besluiten_per_markt"]["bitcoin"] == 30 + 9
    assert alleen_live["punten"]["6_honderd_besluiten_per_markt"]["besluiten_per_markt"]["bitcoin"] == 9
    assert (samen["eerste_dag"], samen["laatste_dag"]) == ("2021-11-01", "2021-12-09")
    # De duurste maand telt het naspelen van die maand mee: november is nagespeeld, december is live.
    assert verslag["kosten"]["duurste_maand_dollar"] == pytest.approx(sum(
        post["dollar"] for post in op.regels("kasboek-live-A1.jsonl") if post["tijd"][:10] <= "2021-12-09"
    ))
