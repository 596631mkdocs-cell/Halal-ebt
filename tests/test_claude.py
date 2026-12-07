"""De aansluiting op de Claude API, getest tegen de echte SDK maar zonder netwerk.

De SDK krijgt een nagemaakte verbinding. Zo zien de tests letterlijk welke aanvraag er
uit zou gaan, en lezen ze een antwoord in de vorm waarin de API het terugstuurt.
"""

import json
import threading
from datetime import datetime

import pytest

anthropic = pytest.importorskip("anthropic")
httpx2 = pytest.importorskip("httpx2")

from halal_ebt.gevoel.claude import SLEUTELNAAM, STANDAARD, ClaudeModel  # noqa: E402
from halal_ebt.gevoel.kostenteller import TARIEVEN, Kostenteller, Verbruik  # noqa: E402
from halal_ebt.gevoel.model import Modelkamer, bovengrens_tokens  # noqa: E402
from halal_ebt.kern import UTC, Vraag  # noqa: E402

HAIKU = "claude-haiku-5-5"
VRAAG = Vraag("de opdracht", "het dossier", 3)
GOED = "POSITIE: 60\nZEKERHEID: 55\nREDEN: Zo zie ik het.\nWEERLEGGING: Een lager slot."


def stroom(tekst, *, schrijf=0, lees=0, uit=250, stop="end_turn", model=HAIKU) -> httpx2.Response:
    """Een antwoord zoals de API het stuurt: eerst een denkblok zonder tekst, dan het antwoord."""
    gebeurtenissen = [
        {
            "type": "message_start",
            "message": {
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {
                    "input_tokens": 12,
                    "cache_creation_input_tokens": schrijf,
                    "cache_read_input_tokens": lees,
                    "output_tokens": 1,
                },
            },
        },
        {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "abc"}},
        {"type": "content_block_stop", "index": 0},
    ]
    if tekst is not None:
        gebeurtenissen += [
            {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": tekst}},
            {"type": "content_block_stop", "index": 1},
        ]
    gebeurtenissen += [
        {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": uit}},
        {"type": "message_stop"},
    ]
    inhoud = "".join(f"event: {g['type']}\ndata: {json.dumps(g)}\n\n" for g in gebeurtenissen)
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=inhoud.encode("utf-8"))


def fout(status: int, soort: str) -> httpx2.Response:
    return httpx2.Response(status, json={"type": "error", "error": {"type": soort, "message": "nagemaakte fout"}})


class Verbinding:
    """Onthoudt elke aanvraag en antwoordt met ``antwoord(nummer)``, geteld vanaf 1."""

    def __init__(self, antwoord):
        self.aanvragen: list[dict] = []
        self._antwoord = antwoord
        self._slot = threading.Lock()

    def __call__(self, request):
        with self._slot:
            self.aanvragen.append(json.loads(request.content))
            nummer = len(self.aanvragen)
        uitkomst = self._antwoord(nummer)
        if isinstance(uitkomst, Exception):
            raise uitkomst
        return uitkomst


def model_met(antwoord, naam=HAIKU, **opties):
    verbinding = Verbinding(antwoord)
    client = anthropic.Anthropic(
        api_key="geen-echte-sleutel",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(verbinding)),
    )
    return ClaudeModel(naam, client=client, **opties), verbinding


def test_een_vraag_die_een_keer_gesteld_wordt_gaat_zonder_cache():
    model, verbinding = model_met(lambda nummer: stroom(GOED), inspanning="medium")
    antwoorden = model.stel(Vraag(VRAAG.opdracht, VRAAG.dossier, 1), 2000)

    assert len(antwoorden) == 1 and antwoorden[0].tekst == GOED
    assert verbinding.aanvragen == [
        {
            "model": HAIKU,
            "max_tokens": 2000,
            "system": [{"type": "text", "text": "de opdracht"}],
            "messages": [{"role": "user", "content": [{"type": "text", "text": "het dossier"}]}],
            "output_config": {"effort": "medium"},
            "stream": True,
        }
    ]


def test_elke_herhaling_is_dezelfde_kale_aanvraag_en_de_eerste_schrijft_de_cache():
    model, verbinding = model_met(
        lambda nummer: stroom(GOED, schrijf=3000) if nummer == 1 else stroom(GOED, lees=3000), inspanning="medium"
    )
    antwoorden = model.stel(VRAAG, 2000)

    assert len(verbinding.aanvragen) == 3 and all(aanvraag == verbinding.aanvragen[0] for aanvraag in verbinding.aanvragen)
    assert verbinding.aanvragen[0] == {
        "model": HAIKU,
        "max_tokens": 2000,
        "system": [{"type": "text", "text": "de opdracht"}],
        "messages": [
            {"role": "user", "content": [{"type": "text", "text": "het dossier", "cache_control": {"type": "ephemeral"}}]}
        ],
        "output_config": {"effort": "medium"},
        "stream": True,
    }
    assert [antwoord.tekst for antwoord in antwoorden] == [GOED] * 3
    assert antwoorden[0].verbruik == Verbruik(invoer=12, cache_geschreven=3000, uitvoer=250)
    assert antwoorden[1].verbruik == antwoorden[2].verbruik == Verbruik(invoer=12, cache_gelezen=3000, uitvoer=250)
    assert all(antwoord.opmerking == "" and antwoord.kenmerk == "msg_test" for antwoord in antwoorden)


def test_zonder_denkniveau_kiest_het_model_zelf():
    model, verbinding = model_met(lambda nummer: stroom(GOED))
    model.stel(Vraag("o", "d", 1), 500)
    assert "output_config" not in verbinding.aanvragen[0] and len(verbinding.aanvragen) == 1


def test_een_weigering_en_een_afgekapt_antwoord_tellen_als_geen_antwoord_maar_kosten_wel():
    model, _ = model_met(
        lambda nummer: [
            stroom("Ik help hier niet mee.", stop="refusal", uit=40),
            stroom(None, stop="max_tokens", uit=2000),
            stroom("POSITIE: 6", stop="max_tokens", uit=2000),
        ][nummer - 1],
        tegelijk=1,
    )
    geweigerd, leeg, afgekapt = model.stel(VRAAG, 2000)
    assert geweigerd.tekst is None and geweigerd.opmerking == "geweigerd" and geweigerd.verbruik.uitvoer == 40
    assert leeg.tekst is None and leeg.opmerking == "gestopt op max_tokens; geen tekst" and leeg.verbruik.uitvoer == 2000
    assert afgekapt.tekst == "POSITIE: 6" and afgekapt.opmerking == "gestopt op max_tokens"


def test_een_ander_model_in_het_antwoord_wordt_gemeld():
    model, _ = model_met(lambda nummer: stroom(GOED, model="claude-opus-4-8"))
    (antwoord,) = model.stel(Vraag("o", "d", 1), 500)
    assert antwoord.opmerking == "model in het antwoord: claude-opus-4-8"


@pytest.mark.parametrize(
    "antwoord, naam",
    [
        (fout(529, "overloaded_error"), "OverloadedError (529)"),
        (fout(500, "api_error"), "InternalServerError (500)"),
        (httpx2.ConnectError("geen verbinding"), "APIConnectionError"),
    ],
)
def test_een_storing_is_geen_antwoord_en_boekt_de_bovengrens(antwoord, naam):
    model, _ = model_met(lambda nummer: antwoord)
    (uitkomst,) = model.stel(Vraag("o", "d", 1), 700)
    assert uitkomst.tekst is None
    assert uitkomst.opmerking == f"geen antwoord: {naam}; verbruik onbekend, bovengrens geboekt"
    assert uitkomst.verbruik == Verbruik(cache_geschreven=bovengrens_tokens(Vraag("o", "d", 1)), uitvoer=700)


@pytest.mark.parametrize("status, soort", [(429, "rate_limit_error"), (402, "billing_error")])
def test_een_limiet_of_een_leeg_tegoed_is_geen_antwoord_en_kost_niets(status, soort):
    model, _ = model_met(lambda nummer: fout(status, soort))
    (uitkomst,) = model.stel(Vraag("o", "d", 1), 700)
    assert uitkomst.tekst is None and uitkomst.verbruik == Verbruik()
    assert uitkomst.opmerking.startswith("geen antwoord:") and f"({status})" in uitkomst.opmerking


@pytest.mark.parametrize(
    "status, soort, klasse",
    [
        (401, "authentication_error", "AuthenticationError"),
        (403, "permission_error", "PermissionDeniedError"),
        (404, "not_found_error", "NotFoundError"),
        (400, "invalid_request_error", "BadRequestError"),
    ],
)
def test_een_fout_in_de_opzet_stopt_alles(status, soort, klasse):
    model, verbinding = model_met(lambda nummer: fout(status, soort))
    with pytest.raises(getattr(anthropic, klasse)):
        model.stel(VRAAG, 700)
    assert len(verbinding.aanvragen) == 1  # na de eerste mislukking gaat er niets meer uit


def test_zonder_sleutel_of_met_een_onbekende_instelling_begint_het_niet(monkeypatch):
    monkeypatch.delenv(SLEUTELNAAM, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "deze-mag-niet-gebruikt-worden")
    with pytest.raises(RuntimeError, match=SLEUTELNAAM):
        ClaudeModel(HAIKU)
    with pytest.raises(ValueError, match="geen tarief"):
        ClaudeModel("claude-onbekend")
    with pytest.raises(ValueError, match="denkniveau"):
        ClaudeModel(HAIKU, inspanning="heel hard")
    with pytest.raises(ValueError, match="tegelijk"):
        ClaudeModel(HAIKU, tegelijk=0)
    assert set(STANDAARD) == set(TARIEVEN)


def test_de_sleutel_komt_uit_de_eigen_variabele(monkeypatch):
    monkeypatch.setenv(SLEUTELNAAM, "sleutel-uit-de-omgeving")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "deze-mag-niet-gebruikt-worden")
    model = ClaudeModel(HAIKU)
    assert model._client.api_key == "sleutel-uit-de-omgeving"
    assert "sleutel-uit-de-omgeving" not in repr(model._client) + repr(model) + str(vars(model))


def test_door_de_modelkamer_komt_het_echte_verbruik_in_het_kasboek(tmp_path):
    model, _ = model_met(
        lambda nummer: stroom(GOED, schrijf=3000) if nummer == 1 else stroom(GOED, lees=3000),
        naam="claude-fable-5-2",
        inspanning="high",
    )
    teller = Kostenteller(tmp_path / "kasboek.jsonl", {"A2": 50.0})
    kamer = Modelkamer(model, teller, "A2", max_uitvoer=2000, klok=lambda: datetime(2026, 12, 7, tzinfo=UTC))
    verslag = kamer.beantwoord(VRAAG)
    # Eerste: 12 in, 3000 naar de cache, 250 uit. Daarna twee keer: 12 in, 3000 uit de cache, 250 uit.
    eerste = (12 * 8 + 3000 * 10 + 250 * 40) / 1e6
    volgende = (12 * 8 + 3000 * 0.20 + 250 * 40) / 1e6
    assert [antwoord["dollar"] for antwoord in verslag["antwoorden"]] == pytest.approx([eerste, volgende, volgende])
    assert verslag["dollar"] == pytest.approx(eerste + 2 * volgende) == pytest.approx(0.061488)
    assert teller.uitgegeven("A2", datetime(2026, 12, 7, tzinfo=UTC)) == pytest.approx(0.061488)
    assert [antwoord["kenmerk"] for antwoord in verslag["antwoorden"]] == ["msg_test"] * 3
