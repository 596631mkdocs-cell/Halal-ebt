"""Het script dat de geplande taak elke dag start: opnieuw proberen, de getuige naar GitHub, en de exitcodes.

De run zelf is hier een nepprogramma dat een vaste rij exitcodes afgeeft en een regel in
de getuige zet. GitHub is een kale git-map op schijf. Elke run kan uit een eigen, verse
kloon draaien en naar een eigen tak schrijven, zoals de sessies van een geplande taak
doen. Er gaat niets het net op.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "live.sh"
VOET = "Co-Authored-By: Claude <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_van_de_test"
TAK = "claude/run-een"
NEP_PYTHON = """#!/usr/bin/env bash
# Doet zich voor als Python: de controle op de SDK, pip, en de run met de volgende exitcode uit de rij.
echo "$*" >> "$NEP_LOG"
case "$1" in
    -c) exit "${NEP_SDK:-0}" ;;
    -m) if [ "$2" = "pip" ]; then exit 0; fi
        read -r code rest < "$NEP_CODES"
        echo "$rest" > "$NEP_CODES"
        if [ -n "${NEP_REGEL:-}" ]; then echo "{\\"regel\\": \\"$NEP_REGEL\\"}" >> "${LIVE_STAAT%/}/getuige.jsonl"; fi
        echo "Live op papier, run van nu:"
        echo "  Klaar."
        exit "${code:-0}" ;;
esac
"""

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("git") is None, reason="het script heeft bash en git nodig"
)


def git(map_: Path, *argumenten: str) -> str:
    omgeving = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    vast = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "init.defaultBranch=main"]
    return subprocess.run([*vast, *argumenten], cwd=map_, check=True, capture_output=True, text=True, env=omgeving).stdout.strip()


class Opstelling:
    """Een kale map die voor GitHub doorgaat, klonen met het script erin, en het nepprogramma."""

    def __init__(self, map_: Path):
        self.map = map_
        self.github, self.kloon, self.staat = map_ / "github.git", map_ / "kloon", map_ / "staat"
        self.log, self.codes = map_ / "aanroepen.txt", map_ / "codes.txt"
        self.staat.mkdir()
        git(map_, "init", "--bare", str(self.github))
        git(map_, "init", str(self.kloon))
        (self.kloon / "scripts").mkdir()
        shutil.copy(SCRIPT, self.kloon / "scripts" / "live.sh")
        git(self.kloon, "add", "scripts/live.sh")
        git(self.kloon, "commit", "-m", "het script")
        git(self.kloon, "remote", "add", "origin", str(self.github))
        git(self.kloon, "push", "origin", "HEAD:refs/heads/main")
        self.python = map_ / "nep-python"
        self.python.write_text(NEP_PYTHON, encoding="utf-8")
        self.python.chmod(0o755)

    def verse_kloon(self, naam: str) -> Path:
        """Een nieuwe kloon van GitHub, zoals een verse sessie hem heeft: alleen de tak met de code."""
        kloon = self.map / naam
        if not kloon.exists():
            git(self.map, "clone", "--single-branch", "--branch", "main", str(self.github), str(kloon))
        return kloon

    def draai(
        self, codes: str, *, regel: str = "", voet: str | None = VOET, tak: str | None = TAK, kloon: Path | None = None, **anders: str
    ) -> subprocess.CompletedProcess:
        self.codes.write_text(codes + "\n", encoding="utf-8")
        self.log.write_text("", encoding="utf-8")
        omgeving = {
            **{naam: waarde for naam, waarde in os.environ.items() if not naam.startswith(("LIVE_", "GIT_", "VOET"))},
            # Zonder eigen instellingen van git: zo draait het script ook in een kale omgeving.
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "PYTHON": str(self.python),
            "LIVE_DATA": str(self.map / "data"),
            "LIVE_STAAT": str(self.staat) + "/",
            "LIVE_NASPELEN": str(self.map / "naspelen"),
            "LIVE_PAUZES": "1 1 1",
            "LIVE_UITLOOP": "0",
            "LIVE_PUSH_PAUZES": "0 0",
            "NEP_LOG": str(self.log),
            "NEP_CODES": str(self.codes),
            "NEP_REGEL": regel,
            **anders,
        }
        if voet is not None:
            omgeving["VOET"] = voet
        if tak is not None:
            omgeving["LIVE_GETUIGE_TAK"] = tak
        # Vanuit een andere map gestart: het script zoekt zelf de kloon op waar het in staat.
        script = (kloon or self.kloon) / "scripts" / "live.sh"
        return subprocess.run(["bash", str(script)], cwd=self.map, env=omgeving, capture_output=True, text=True, timeout=120)

    def runs(self) -> list[str]:
        return [regel for regel in self.log.read_text("utf-8").splitlines() if regel.startswith("-m halal_ebt")]

    def takken(self) -> list[str]:
        """De takken op GitHub, zonder die van de code."""
        namen = git(self.github, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()
        return sorted(naam for naam in namen if naam != "main")

    def getuige_op_github(self, tak: str = TAK) -> list[str]:
        """De commits op een tak met de getuige, nieuw naar oud, of niets als de tak er niet is."""
        return git(self.github, "rev-list", f"refs/heads/{tak}").split() if tak in self.takken() else []

    def stand(self) -> list[str]:
        return (self.staat / "getuige-gestuurd.txt").read_text("utf-8").split()


@pytest.fixture
def op(tmp_path) -> Opstelling:
    return Opstelling(tmp_path)


def blob_van(tekst: str) -> str:
    """De vingerafdruk die git aan een bestand met deze inhoud geeft."""
    return subprocess.run(
        ["git", "hash-object", "--stdin"], input=tekst, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_het_script_draait_de_run_met_de_vaste_mappen_en_stuurt_de_getuige(op):
    klaar = op.draai("0", regel="een")
    assert klaar.returncode == 0, klaar.stdout + klaar.stderr
    assert op.runs() == [
        f"-m halal_ebt.gevoel.draai live --data {op.map / 'data'} --staat {op.staat}/ --naspelen {op.map / 'naspelen'}"
    ]
    # Op GitHub staat één commit met alleen de getuige, ondertekend met de regels die de sessie meegaf.
    (commit,) = op.getuige_op_github()
    blob = blob_van('{"regel": "een"}\n')
    regels = klaar.stdout.splitlines()
    assert regels[0].startswith("Dagelijkse run, gestart op 20") and " met de code van " in regels[0]
    assert regels[1:] == [
        "Live op papier, run van nu:",
        "  Klaar.",
        f"De getuige telt 1 regels (vingerafdruk van het bestand: {blob}).",
        f"De getuige staat op GitHub: commit {commit} op tak {TAK}.",
        "Exitcode 0.",
    ]
    assert git(op.github, "ls-tree", "--name-only", "-r", commit) == "getuige.jsonl"
    assert git(op.github, "show", f"{commit}:getuige.jsonl") == '{"regel": "een"}'
    assert git(op.github, "rev-parse", f"{commit}:getuige.jsonl") == blob
    bericht = git(op.github, "log", "-1", "--format=%B", commit)
    assert bericht == f"Getuige van live op papier: 1 regels\n\n{VOET}"
    assert git(op.github, "log", "-1", "--format=%an <%ae>", commit) == "Claude <noreply@anthropic.com>"
    # De tak van de code is niet aangeraakt, en in de kloon is niets veranderd.
    assert git(op.github, "rev-parse", "refs/heads/main") == git(op.kloon, "rev-parse", "HEAD")
    assert git(op.kloon, "status", "--porcelain") == ""
    # Wat er gestuurd is, staat bij de boeken: daar leest de volgende run het.
    assert op.stand() == [commit, blob, TAK]

    # Zonder nieuwe regel komt er niets bij, ook niet vanuit een andere sessie met een andere tak.
    stil = op.draai("0", tak="claude/run-stil", kloon=op.verse_kloon("stil"))
    assert stil.returncode == 0 and "De getuige" not in stil.stdout
    assert op.takken() == [TAK] and op.getuige_op_github() == [commit]


def test_elke_sessie_schrijft_naar_haar_eigen_tak_en_de_commits_vormen_toch_een_keten(op):
    assert op.draai("0", regel="een").returncode == 0
    (eerste,) = op.getuige_op_github()

    # De volgende run draait in een verse sessie: een nieuwe kloon, een andere tak. De vorige commit is de ouder.
    tweede_run = op.draai("0", regel="twee", tak="claude/run-twee", kloon=op.verse_kloon("tweede"))
    assert tweede_run.returncode == 0, tweede_run.stdout + tweede_run.stderr
    tweede, ouder = op.getuige_op_github("claude/run-twee")
    assert ouder == eerste and op.getuige_op_github() == [eerste]  # de tak van de eerste sessie blijft zoals hij was
    assert git(op.github, "show", f"{tweede}:getuige.jsonl").splitlines() == ['{"regel": "een"}', '{"regel": "twee"}']
    assert op.stand() == [tweede, blob_van('{"regel": "een"}\n{"regel": "twee"}\n'), "claude/run-twee"]

    # Is de tak van de vorige sessie weg maar de commit nog op te halen, dan blijft de keten heel.
    git(op.github, "update-ref", "-d", "refs/heads/claude/run-twee")
    derde_run = op.draai("0", regel="drie", tak="claude/run-drie", kloon=op.verse_kloon("derde"))
    assert derde_run.returncode == 0, derde_run.stdout + derde_run.stderr
    derde = op.stand()[0]
    assert op.getuige_op_github("claude/run-drie") == [derde, tweede, eerste]

    # Is de vorige commit nergens meer te vinden, dan gaat de getuige toch: het hele bestand zit in elke commit.
    for tak in op.takken():
        git(op.github, "update-ref", "-d", f"refs/heads/{tak}")
    git(op.github, "gc", "--prune=now", "--quiet")
    vierde_run = op.draai("0", regel="vier", tak="claude/run-vier", kloon=op.verse_kloon("vierde"))
    assert vierde_run.returncode == 0, vierde_run.stdout + vierde_run.stderr
    (vierde,) = op.getuige_op_github("claude/run-vier")
    assert len(git(op.github, "show", f"{vierde}:getuige.jsonl").splitlines()) == 4

    # Onzin in het bestand met de stand houdt niets tegen en komt in geen enkele opdracht terecht.
    (op.staat / "getuige-gestuurd.txt").write_text("--upload-pack=kwaad x $(touch gekraakt) y\n", encoding="utf-8")
    vijfde_run = op.draai("0", regel="vijf", tak="claude/run-vijf", kloon=op.verse_kloon("vijfde"))
    assert vijfde_run.returncode == 0, vijfde_run.stdout + vijfde_run.stderr
    (vijfde,) = op.getuige_op_github("claude/run-vijf")
    assert op.stand()[0] == vijfde and not list(op.map.rglob("gekraakt"))

    # Dezelfde tak twee keer kan ook: dan komt de nieuwe commit bovenop de vorige.
    assert op.draai("0", regel="zes", tak="claude/run-vijf", kloon=op.verse_kloon("zesde")).returncode == 0
    assert op.getuige_op_github("claude/run-vijf")[1:] == [vijfde]


def test_zolang_er_iets_open_staat_probeert_het_script_het_opnieuw(op):
    klaar = op.draai("1 1 0", regel="een")
    assert klaar.returncode == 0 and len(op.runs()) == 3
    assert klaar.stdout.count("Over 0 minuten opnieuw.") == 2 and klaar.stdout.rstrip().endswith("Exitcode 0.")
    assert len(op.getuige_op_github()) == 1  # de getuige gaat één keer, na de laatste poging

    # Blijft er iets open staan, dan houdt het na de laatste pauze op en meldt het dat.
    open_ = op.draai("1 1 1 1 0", regel="twee")
    assert open_.returncode == 1 and len(op.runs()) == 4 and open_.stdout.rstrip().endswith("Exitcode 1.")
    assert len(op.getuige_op_github()) == 2  # wat er wel is vastgelegd, staat op GitHub


@pytest.mark.parametrize("code, gestuurd", [(2, True), (6, False), (4, True), (5, True), (8, True)])
def test_bij_een_run_die_stopt_gaat_de_exitcode_door_en_wordt_niets_opnieuw_geprobeerd(op, code, gestuurd):
    klaar = op.draai(f"{code} 0", regel="een")
    assert klaar.returncode == code and len(op.runs()) == 1 and klaar.stdout.rstrip().endswith(f"Exitcode {code}.")
    # Is een andere run bezig, dan stuurt die zelf. In elk ander geval gaat mee wat er ligt en nog niet gestuurd is.
    assert bool(op.getuige_op_github()) is gestuurd


def test_staat_de_getuige_niet_op_github_dan_is_de_run_niet_stil_klaar(op):
    zonder = op.draai("0", regel="een", voet=None)
    assert zonder.returncode == 7 and "LET OP: de getuige is niet naar GitHub gestuurd: de regels voor het eind" in zonder.stdout
    for tak in (None, "", "geen geldige..naam"):
        zonder_tak = op.draai("0", tak=tak)
        assert zonder_tak.returncode == 7 and "(LIVE_GETUIGE_TAK) ontbreekt" in zonder_tak.stdout
    assert op.takken() == [] and not (op.staat / "getuige-gestuurd.txt").exists()
    # Wat er ligt, staat wel in de uitvoer: de vingerafdruk van het bestand op dat moment.
    blob = blob_van('{"regel": "een"}\n')
    assert f"De getuige telt 1 regels (vingerafdruk van het bestand: {blob})." in zonder.stdout

    shutil.move(op.github, op.map / "weg.git")  # GitHub is niet te bereiken
    onbereikbaar = op.draai("0")
    assert onbereikbaar.returncode == 7 and "LET OP: de getuige is niet naar GitHub gestuurd: de push lukte niet" in onbereikbaar.stdout
    # Een andere uitkomst van de run blijft staan: die zegt meer dan de getuige.
    assert op.draai("4").returncode == 4

    shutil.move(op.map / "weg.git", op.github)
    hersteld = op.draai("0")
    assert hersteld.returncode == 0 and len(op.getuige_op_github()) == 1  # de volgende run stuurt alles alsnog

    # Een tak waar al iets anders op staat, wordt niet overschreven.
    git(op.github, "update-ref", "refs/heads/claude/bezet", "refs/heads/main")
    bezet = op.draai("0", regel="twee", tak="claude/bezet")
    assert bezet.returncode == 7 and "de push lukte niet" in bezet.stdout
    assert git(op.github, "rev-parse", "refs/heads/claude/bezet") == git(op.github, "rev-parse", "refs/heads/main")


def test_zonder_getuige_valt_er_niets_te_sturen_en_zonder_sdk_draait_de_run_toch(op):
    klaar = op.draai("0", NEP_SDK="1")
    assert klaar.returncode == 0 and op.takken() == []
    assert "LET OP: de SDK van Anthropic is niet te installeren; de reeksen worden wel bijgewerkt" in klaar.stdout
    aanroepen = op.log.read_text("utf-8").splitlines()
    assert aanroepen[0] == "-c import anthropic" and aanroepen[1] == "-m pip install --quiet anthropic>=2.17,<3"
    assert len(op.runs()) == 1
    # Is de SDK er, dan wordt er niets geïnstalleerd.
    op.draai("0")
    assert not any("pip" in regel for regel in op.log.read_text("utf-8").splitlines())
