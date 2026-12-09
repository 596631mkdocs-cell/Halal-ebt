"""De koersbronnen van live: Kraken en de oefenrekening van Trading 212, zonder dat er iets het net op gaat.

Elke test geeft de bron een eigen ``haal`` die een vast antwoord teruggeeft, of vervangt
``urlopen``. Getoetst wordt wat de bron uit een antwoord haalt, wat hij weigert, hoe vaak
hij het opnieuw probeert, en dat er in een melding nooit een koers staat.
"""

import io
import json
import re
import urllib.error
from datetime import datetime, timedelta

import pytest

from halal_ebt.gevoel import bronnen
from halal_ebt.gevoel.bronnen import BronFout, Bronnen, Kraken, Trading212
from halal_ebt.kern import UTC

NU = datetime(2026, 12, 9, 9, 10, 3, tzinfo=UTC)
DAG = 86400
D1 = int(datetime(2026, 12, 5, tzinfo=UTC).timestamp())


class Net:
    """Een verzonnen net: per stukje van de URL een rij antwoorden, en een klok die niet echt slaapt.

    De antwoorden komen in volgorde; het laatste blijft daarna gelden. Een antwoord dat zelf een lijst is, staat
    dus in een rij van één: ``{"equity/positions": [[...]]}``.
    """

    def __init__(self, antwoorden: dict):
        self.antwoorden = {stuk: list(rij) if isinstance(rij, list) else [rij] for stuk, rij in antwoorden.items()}
        assert all(self.antwoorden.values()), "geef elk stukje van de URL minstens één antwoord"
        self.gevraagd: list[str] = []
        self.geslapen: list[float] = []
        self.tijd = 100.0

    def haal(self, url: str) -> bytes:
        self.gevraagd.append(url)
        self.tijd += 0.2  # een aanvraag duurt even
        for stuk, rij in self.antwoorden.items():
            if stuk in url:
                antwoord = rij.pop(0) if len(rij) > 1 else rij[0]
                if isinstance(antwoord, BaseException):
                    raise antwoord
                return antwoord if isinstance(antwoord, bytes) else json.dumps(antwoord).encode("utf-8")
        raise AssertionError(f"onverwachte aanvraag: {url}")

    def slaap(self, seconden: float) -> None:
        self.geslapen.append(round(seconden, 3))
        self.tijd += seconden

    def keuzes(self) -> dict:
        return {"klok": lambda: NU, "slaap": self.slaap, "tik": lambda: self.tijd}

    def kraken(self) -> Kraken:
        return Kraken(self.haal, **self.keuzes())

    def trading212(self) -> Trading212:
        return Trading212(self.haal, **self.keuzes())


def ticker(bied: str, laat: str, paar: str = "XXBTZEUR") -> dict:
    return {"error": [], "result": {paar: {"a": [laat, "1", "1.000"], "b": [bied, "1", "1.000"], "c": ["0", "0"]}}}


def kaarsen(begins: list[int], last: int, paar: str = "XXBTZEUR") -> dict:
    rijen = [[begin, "100.0", "110.0", "90.0", f"{105 + nummer}.5", "104.0", "12.5", 99] for nummer, begin in enumerate(begins)]
    return {"error": [], "result": {paar: rijen, "last": last}}


def positie(ticker_: str, prijs, munt: str = "EUR", isin: str | None = None, **anders) -> dict:
    instrument = {"ticker": ticker_, "currency": munt, "name": "een ETC"}
    if isin is not None:
        instrument["isin"] = isin
    return {"instrument": instrument, "currentPrice": prijs, "quantity": 1, "averagePricePaid": 1.0, **anders}


GOUD, ZILVER = bronnen.TRADING212_TICKERS["goud"], bronnen.TRADING212_TICKERS["zilver"]


def zonder_koers(tekst: str) -> bool:
    """Staat er in deze melding geen getal met cijfers achter de komma?"""
    return re.search(r"\d[.,]\d", tekst) is None


# ---------------------------------------------------------------------------- Kraken


def test_kraken_geeft_de_afgesloten_dagkaarsen():
    net = Net({"OHLC": kaarsen([D1, D1 + DAG, D1 + 2 * DAG], last=D1 + DAG)})
    koersen = net.kraken().kaarsen("bitcoin")
    assert net.gevraagd == ["https://api.kraken.com/0/public/OHLC?pair=XBTEUR&interval=1440"]
    # De laatste rij is de lopende kaars en valt weg. Een dagkaars is bekend als hij sluit: om middernacht.
    assert [(koers.instrument, koers.tijd, koers.slot) for koers in koersen] == [
        ("bitcoin", datetime(2026, 12, 6, tzinfo=UTC), 105.5),
        ("bitcoin", datetime(2026, 12, 7, tzinfo=UTC), 106.5),
    ]
    # Alleen de lopende kaars in het antwoord: dan ligt er nog niets vast.
    ether = Net({"OHLC": kaarsen([D1], last=D1, paar="XETHZEUR")})
    assert ether.kraken().kaarsen("ether") == [] and ether.gevraagd[0].endswith("OHLC?pair=ETHEUR&interval=1440")


@pytest.mark.parametrize(
    "antwoord, melding",
    [
        ({"error": ["EGeneral:Too many requests"], "result": {}}, "Kraken meldde een fout voor bitcoin"),
        ({"error": [], "result": {"XXBTZEUR": [[D1 + 3600, "1.5", "1.5", "1.5", "1.5", "1.5", "1", 1], [D1 + DAG]], "last": D1 + DAG}},
         "de dagkaarsen kloppen niet voor bitcoin"),
        ({"error": [], "result": {"XXBTZEUR": [[D1, "1.5", "1.5", "1.5", "geen", "1.5", "1", 1], [D1 + DAG]], "last": D1 + DAG}},
         "de dagkaarsen kloppen niet voor bitcoin"),
        ({"error": [], "result": {"XXBTZEUR": [[D1 + DAG, "1.5", "1.5", "1.5", "1.5", "1.5", "1", 1], [D1, "1.5", "1.5", "1.5", "1.5"], [D1]], "last": D1 + DAG}},
         "de dagkaarsen kloppen niet voor bitcoin"),
        ({"error": []}, "het antwoord van Kraken voor bitcoin heeft niet de vorm van dagkaarsen"),
        ({"error": [], "result": {"last": D1}}, "het antwoord van Kraken voor bitcoin heeft niet de vorm van dagkaarsen"),
        ({"error": [], "result": {"XXBTZEUR": [[D1], [D1 + DAG]], "last": D1 + DAG}}, "het antwoord van Kraken voor bitcoin heeft niet de vorm van dagkaarsen"),
        ([1, 2, 3], "het antwoord van Kraken voor bitcoin heeft niet de vorm van dagkaarsen"),
    ],
)  # fmt: skip
def test_kraken_weigert_dagkaarsen_die_niet_kloppen(antwoord, melding):
    net = Net({"OHLC": [antwoord]})
    with pytest.raises(BronFout) as fout:
        net.kraken().kaarsen("bitcoin")
    assert str(fout.value) == melding and not fout.value.opnieuw and len(net.gevraagd) == 1


def test_kraken_geeft_het_midden_van_bied_en_laat():
    net = Net({"pair=XBTEUR": ticker("100.0", "101.0"), "pair=ETHEUR": ticker("10.5", "10.5", "XETHZEUR")})
    meting = net.kraken().nu(["bitcoin", "ether"])
    assert net.gevraagd == ["https://api.kraken.com/0/public/Ticker?pair=XBTEUR", "https://api.kraken.com/0/public/Ticker?pair=ETHEUR"]
    assert meting.prijzen == {"bitcoin": 100.5, "ether": 10.5} and meting.problemen == {} and meting.tijd == NU
    assert meting.bron == {"bitcoin": "kraken:XBTEUR:midden van bied en laat", "ether": "kraken:ETHEUR:midden van bied en laat"}
    # Tussen twee aanvragen bij dezelfde bron zit een tussenpoos. De eerste aanvraag wacht nergens op.
    assert net.geslapen == [bronnen.TUSSENPOOS]


@pytest.mark.parametrize(
    "antwoord, melding",
    [
        ({"error": ["EService:Unavailable"], "result": {}}, "Kraken meldde een fout"),
        ([], "Kraken meldde een fout"),
        ({"error": [], "result": {}}, "het antwoord van Kraken heeft niet de vorm van een koers"),
        ({"error": [], "result": {"a": {"a": ["1.5"], "b": ["1.4"]}, "b": {"a": ["1.5"], "b": ["1.4"]}}}, "het antwoord van Kraken heeft niet de vorm van een koers"),
        ({"error": [], "result": {"XXBTZEUR": {"a": [], "b": ["1.4"]}}}, "het antwoord van Kraken heeft niet de vorm van een koers"),
        (ticker("0", "101.5"), "het antwoord van Kraken heeft niet de vorm van een koers"),
        (ticker("-3.5", "101.5"), "het antwoord van Kraken heeft niet de vorm van een koers"),
        (ticker("nan", "101.5"), "het antwoord van Kraken heeft niet de vorm van een koers"),
        (ticker("100.5", "inf"), "het antwoord van Kraken heeft niet de vorm van een koers"),
        (ticker("100.5", "veel"), "het antwoord van Kraken heeft niet de vorm van een koers"),
        (ticker("101.5", "100.5"), "de laatprijs van Kraken ligt onder de biedprijs"),
    ],
)  # fmt: skip
def test_kraken_geeft_geen_koers_van_nu_uit_een_antwoord_dat_niet_klopt(antwoord, melding):
    net = Net({"pair=XBTEUR": [antwoord], "pair=ETHEUR": ticker("10.5", "10.7", "XETHZEUR")})
    meting = net.kraken().nu(["bitcoin", "ether"])
    # De ene markt zonder koers houdt de andere niet tegen. In de melding staat geen koers.
    assert meting.problemen == {"bitcoin": melding} and zonder_koers(melding)
    assert meting.prijzen == {"ether": pytest.approx(10.6)} and list(meting.bron) == ["ether"]


# ----------------------------------------------------------------------- Trading 212


def test_trading212_leest_de_koers_van_de_aangehouden_etcs():
    posities = [
        positie("AAPL_US_EQ", 250.5, "USD"),
        positie(GOUD[0], 312.25, isin=GOUD[1]),
        positie(ZILVER[0], "41.5"),  # zonder ISIN in het antwoord: dan beslist de ticker
    ]
    net = Net({"equity/positions": [posities]})
    meting = net.trading212().nu(["goud", "zilver"])
    assert net.gevraagd == ["https://demo.trading212.com/api/v0/equity/positions"]  # één aanvraag voor beide metalen
    assert meting.prijzen == {"goud": 312.25, "zilver": 41.5} and meting.problemen == {} and meting.tijd == NU
    assert meting.bron == {"goud": "trading212:PHAUa_EQ:currentPrice", "zilver": "trading212:PHAGa_EQ:currentPrice"}

    # Dezelfde posities in een omhulsel met ``items``, en met de ticker op het hoogste niveau.
    oud = [{"ticker": GOUD[0], "currentPrice": 312.25, "instrument": {"currency": "EUR"}}]
    meting = Net({"equity/positions": [{"items": oud, "nextPagePath": None}]}).trading212().nu(["goud"])
    assert meting.prijzen == {"goud": 312.25}


@pytest.mark.parametrize(
    "posities, melding",
    [
        ([positie(ZILVER[0], 41.5)], "de oefenrekening houdt geen positie in PHAUa_EQ aan"),
        ([positie(GOUD[0], 312.25, "USD")], "PHAUa_EQ staat op de oefenrekening niet in euro"),
        ([{"ticker": GOUD[0], "currentPrice": 312.25}], "PHAUa_EQ staat op de oefenrekening niet in euro"),
        ([positie(GOUD[0], 312.25, isin="IE00B579F325")], "PHAUa_EQ heeft op de oefenrekening een andere ISIN dan JE00B1VS3770"),
        ([positie(GOUD[0], None)], "de oefenrekening geeft geen koers voor PHAUa_EQ"),
        ([positie(GOUD[0], 0)], "de oefenrekening geeft geen koers voor PHAUa_EQ"),
        ([positie(GOUD[0], "onbekend")], "de oefenrekening geeft geen koers voor PHAUa_EQ"),
        ([positie(GOUD[0], float("nan"))], "de oefenrekening geeft geen koers voor PHAUa_EQ"),
        (["PHAUa_EQ", 312.25, None], "de oefenrekening houdt geen positie in PHAUa_EQ aan"),
    ],
)
def test_trading212_geeft_geen_koers_uit_een_positie_die_niet_klopt(posities, melding):
    net = Net({"equity/positions": [[*posities, positie(ZILVER[0], 41.5, isin=ZILVER[1])]]})
    meting = net.trading212().nu(["goud", "zilver"])
    assert meting.problemen == {"goud": melding} and meting.prijzen == {"zilver": 41.5}
    assert "312" not in melding


@pytest.mark.parametrize("antwoord", [{"code": "Unauthorized"}, "tekst", 12.5, None, {"items": "geen lijst"}])
def test_trading212_zonder_lijst_van_posities_geeft_voor_geen_enkel_metaal_een_koers(antwoord):
    meting = Net({"equity/positions": [antwoord]}).trading212().nu(["goud", "zilver"])
    assert meting.prijzen == {} and meting.bron == {}
    assert meting.problemen == {metaal: "het antwoord van Trading 212 is geen lijst van posities" for metaal in ("goud", "zilver")}


def test_trading212_niet_te_bereiken_geeft_de_reden_bij_elk_metaal():
    net = Net({"equity/positions": BronFout("de bron antwoordde met status 403")})
    meting = net.trading212().nu(["goud", "zilver"])
    assert meting.problemen == {"goud": "de bron antwoordde met status 403", "zilver": "de bron antwoordde met status 403"}
    assert meting.prijzen == {} and len(net.gevraagd) == 1  # een weigering gaat niet over: niet opnieuw proberen


# ------------------------------------------------------------ opnieuw proberen en wachten


def test_een_storing_die_over_kan_gaan_wordt_een_paar_keer_opnieuw_geprobeerd():
    storing = BronFout("de bron antwoordde met status 503", opnieuw=True)
    net = Net({"Ticker": [storing, storing, ticker("100.0", "101.0")]})
    meting = net.kraken().nu(["bitcoin"])
    assert meting.prijzen == {"bitcoin": 100.5} and len(net.gevraagd) == 3
    # Na een mislukte poging eerst de pauze, dan wat er nog over is van de tussenpoos sinds de vorige aanvraag.
    assert net.geslapen == [bronnen.PAUZE, bronnen.PAUZE]

    net = Net({"Ticker": [storing]})
    meting = net.kraken().nu(["bitcoin"])
    assert meting.problemen == {"bitcoin": "de bron antwoordde met status 503"} and len(net.gevraagd) == bronnen.POGINGEN


def test_een_antwoord_dat_geen_json_is_telt_als_storing():
    net = Net({"Ticker": [b"<html>even geduld</html>", ticker("100.0", "101.0")]})
    assert net.kraken().nu(["bitcoin"]).prijzen == {"bitcoin": 100.5} and len(net.gevraagd) == 2
    net = Net({"OHLC": [b"\xff\xfe geen tekst"]})
    with pytest.raises(BronFout, match="het antwoord van de bron is geen JSON"):
        net.kraken().kaarsen("bitcoin")
    assert len(net.gevraagd) == bronnen.POGINGEN


def test_tussen_twee_aanvragen_bij_dezelfde_bron_zit_een_tussenpoos():
    net = Net({"equity/positions": [[positie(GOUD[0], 312.25)]]})
    bron = net.trading212()
    bron.nu(["goud"])
    assert net.geslapen == []
    bron.nu(["goud"])  # meteen erna: wachten tot de tussenpoos om is
    assert net.geslapen == [bronnen.TUSSENPOOS]
    net.tijd += 60.0
    bron.nu(["goud"])  # een minuut later: niet wachten
    assert net.geslapen == [bronnen.TUSSENPOOS] and bronnen.TUSSENPOOS > 1.0  # Trading 212 staat er één per seconde toe


# ------------------------------------------------------------------------ de aanvraag


class Antwoord(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *fout):
        return False


def test_de_aanvraag_leest_alleen_en_zet_zelf_geen_inlog(monkeypatch):
    gezien = []

    def urlopen(aanvraag, timeout):
        gezien.append((aanvraag, timeout))
        return Antwoord(b'{"goed": true}')

    monkeypatch.setattr(bronnen.urllib.request, "urlopen", urlopen)
    assert bronnen._haal("https://demo.trading212.com/api/v0/equity/positions") == b'{"goed": true}'
    (aanvraag, wachttijd), = gezien
    koppen = {naam.lower(): waarde for naam, waarde in aanvraag.header_items()}
    # De inlog komt van de omgeving. In de koppen staat niets over wie er vraagt of voor welk project.
    assert koppen == {"user-agent": "koersen-lezer/0.1", "accept": "application/json"}
    assert aanvraag.get_method() == "GET" and aanvraag.data is None and wachttijd == bronnen.WACHTTIJD


@pytest.mark.parametrize(
    "fout, melding, opnieuw",
    [
        (urllib.error.HTTPError("u", 429, "Too Many Requests", None, None), "de bron antwoordde met status 429", True),
        (urllib.error.HTTPError("u", 500, "Server Error", None, None), "de bron antwoordde met status 500", True),
        (urllib.error.HTTPError("u", 503, "Unavailable", None, None), "de bron antwoordde met status 503", True),
        (urllib.error.HTTPError("u", 401, "Unauthorized", None, None), "de bron antwoordde met status 401", False),
        (urllib.error.HTTPError("u", 403, "Forbidden", None, None), "de bron antwoordde met status 403", False),
        (urllib.error.HTTPError("u", 404, "Not Found", None, None), "de bron antwoordde met status 404", False),
        (urllib.error.URLError("geen verbinding"), "de bron was niet te bereiken (URLError)", True),
        (TimeoutError("te laat"), "de bron was niet te bereiken (TimeoutError)", True),
        (ConnectionResetError("weg"), "de bron was niet te bereiken (ConnectionResetError)", True),
    ],
)
def test_een_mislukte_aanvraag_wordt_een_bronfout_zonder_iets_uit_het_antwoord(monkeypatch, fout, melding, opnieuw):
    def urlopen(aanvraag, timeout):
        raise fout

    monkeypatch.setattr(bronnen.urllib.request, "urlopen", urlopen)
    with pytest.raises(BronFout) as gevangen:
        bronnen._haal("https://api.kraken.com/0/public/Ticker?pair=XBTEUR")
    assert str(gevangen.value) == melding and gevangen.value.opnieuw is opnieuw
    assert gevangen.value.__cause__ is None and gevangen.value.__suppress_context__  # niets van het antwoord gaat mee


# ---------------------------------------------------------------- de bronnen samen


def test_de_bronnen_sturen_munten_naar_kraken_en_metalen_naar_de_oefenrekening():
    net = Net({
        "OHLC": kaarsen([D1, D1 + DAG], last=D1),
        "Ticker": ticker("100.0", "101.0"),
        "equity/positions": [[positie(GOUD[0], 312.25), positie(ZILVER[0], 41.5)]],
    })  # fmt: skip
    samen = Bronnen(net.kraken(), net.trading212())
    assert [koers.slot for koers in samen.kaarsen("bitcoin")] == [105.5]
    assert samen.nu(["bitcoin"]).prijzen == {"bitcoin": 100.5}
    assert samen.nu(["zilver", "goud"]).prijzen == {"zilver": 41.5, "goud": 312.25}
    assert [url.split("/")[2] for url in net.gevraagd] == ["api.kraken.com", "api.kraken.com", "demo.trading212.com"]
    for markten in (["bitcoin", "goud"], ["platina"], ["goud", "koper"]):
        with pytest.raises(ValueError, match="per groep"):
            samen.nu(markten)
    assert len(net.gevraagd) == 3


def test_zonder_eigen_haal_gebruikt_een_bron_de_echte_aanvraag_en_de_echte_klok(monkeypatch):
    gezien = []
    monkeypatch.setattr(bronnen, "_haal", lambda url: gezien.append(url) or json.dumps(ticker("100.0", "101.0")).encode())
    voor = datetime.now(UTC)
    meting = Bronnen().nu(["bitcoin"])
    assert gezien == ["https://api.kraken.com/0/public/Ticker?pair=XBTEUR"]
    assert voor <= meting.tijd <= datetime.now(UTC) + timedelta(seconds=1) and meting.prijzen == {"bitcoin": 100.5}


def test_de_controle_van_de_bronnen_zegt_per_markt_of_het_lukte_en_noemt_geen_koers():
    net = Net({
        "OHLC": kaarsen([D1, D1 + DAG, D1 + 2 * DAG], last=D1 + DAG),
        "Ticker": ticker("100.5", "101.5"),
        "equity/positions": [[positie(GOUD[0], 312.25), positie(ZILVER[0], 41.5)]],
    })  # fmt: skip
    goed, regels = bronnen.controleer(Bronnen(net.kraken(), net.trading212()))
    assert goed and regels == [
        "Kraken, dagkaarsen van bitcoin: 2 afgesloten, de laatste sloot op 2026-12-07 00:00 UTC",
        "Kraken, dagkaarsen van ether: 2 afgesloten, de laatste sloot op 2026-12-07 00:00 UTC",
        "Kraken, koers van nu van bitcoin: ja",
        "Kraken, koers van nu van ether: ja",
        "Trading 212, koers van nu van goud: ja",
        "Trading 212, koers van nu van zilver: ja",
    ]
    assert all(zonder_koers(regel) for regel in regels)

    net = Net({
        "OHLC": [BronFout("de bron antwoordde met status 403"), kaarsen([D1], last=D1)],
        "pair=XBTEUR": ticker("101.5", "100.5"),
        "pair=ETHEUR": ticker("10.5", "10.7"),
        "equity/positions": [[positie(GOUD[0], None)]],
    })  # fmt: skip
    goed, regels = bronnen.controleer(Bronnen(net.kraken(), net.trading212()))
    assert not goed and regels == [
        "Kraken, dagkaarsen van bitcoin: NEE (de bron antwoordde met status 403)",
        "Kraken, dagkaarsen van ether: 0 afgesloten, NEE (geen enkele kaars)",
        "Kraken, koers van nu van bitcoin: NEE (de laatprijs van Kraken ligt onder de biedprijs)",
        "Kraken, koers van nu van ether: ja",
        "Trading 212, koers van nu van goud: NEE (de oefenrekening geeft geen koers voor PHAUa_EQ)",
        "Trading 212, koers van nu van zilver: NEE (de oefenrekening houdt geen positie in PHAGa_EQ aan)",
    ]
    assert all(zonder_koers(regel) for regel in regels)
