#!/usr/bin/env bash
# De dagelijkse run van live op papier, zoals een geplande taak hem start.
#
#     VOET="<de regels waarmee een commit van deze sessie eindigt>" bash scripts/live.sh
#
# Het script doet vier dingen, in deze volgorde:
#   1. het zorgt dat de SDK van Anthropic er is (alleen nodig als er een vraag uitgaat);
#   2. het draait de run, en zolang die meldt dat er nog iets open staat, probeert het
#      het na een pauze opnieuw: een dagkaars die nog niet vastligt of een storing is
#      meestal binnen het uur voorbij;
#   3. het stuurt de getuige naar GitHub, naar de tak ``getuige``: het moment waarop ze
#      daar aankomt, is het bewijs van het tijdstip van de besluiten;
#   4. het wacht tot de bestanden op de gedeelde schijf staan.
#
# Wat het afdrukt bevat geen koers en geen besluit: alleen aantallen en meldingen.
#
# Exitcodes: die van de run (0 klaar, 1 er staat nog iets open, 2 geweigerd, 4 de
# bestanden horen niet bij elkaar, 5 een fout in de opzet, 6 er draait al een run), en
# 7 als de run klaar is maar de getuige niet op GitHub staat.
set -u

cd "$(dirname "$0")/.." || exit 5

PY="${PYTHON:-python3}"
DATA="${LIVE_DATA:-/mnt/project-files/halal-ebt/data-live/}"
STAAT="${LIVE_STAAT:-/mnt/project-files/halal-ebt/duel/live/}"
NASPELEN="${LIVE_NASPELEN:-/mnt/project-files/halal-ebt/duel/naspelen/}"
PAUZES="${LIVE_PAUZES:-600 1200 1800}"  # seconden tot de volgende poging, zolang er nog iets open staat
UITLOOP="${LIVE_UITLOOP:-15}"           # seconden wachten aan het eind: de gedeelde schijf schrijft met vertraging
TAK="${LIVE_GETUIGE_TAK:-getuige}"
PUSH_PAUZES="${LIVE_PUSH_PAUZES:-0 2 4 8 16}"  # seconden vóór elke poging om de getuige te sturen

echo "Dagelijkse run, gestart op $(date -u +%Y-%m-%dT%H:%M:%SZ) met de code van $(git rev-parse --short HEAD 2>/dev/null || echo onbekend)"

if ! "$PY" -c "import anthropic" >/dev/null 2>&1; then
    "$PY" -m pip install --quiet "anthropic>=2.17,<3" >/dev/null 2>&1
    if ! "$PY" -c "import anthropic" >/dev/null 2>&1; then
        echo "LET OP: de SDK van Anthropic is niet te installeren; de reeksen worden wel bijgewerkt"
    fi
fi

code=1
for pauze in 0 $PAUZES; do
    if [ "$pauze" -gt 0 ]; then
        echo "Over $((pauze / 60)) minuten opnieuw."
        sleep "$pauze"
    fi
    PYTHONPATH=src "$PY" -m halal_ebt.gevoel.draai live --data "$DATA" --staat "$STAAT" --naspelen "$NASPELEN"
    code=$?
    [ "$code" -eq 1 ] || break
done

stuur_getuige() {
    local bestand="${STAAT%/}/getuige.jsonl" ouder blob boom commit regels wacht
    [ -s "$bestand" ] || return 0
    if [ -z "${VOET:-}" ]; then
        echo "LET OP: de getuige is niet naar GitHub gestuurd: de regels voor het eind van de commit (VOET) ontbreken"
        return 1
    fi
    git config user.name >/dev/null 2>&1 || export GIT_AUTHOR_NAME=Claude GIT_COMMITTER_NAME=Claude
    git config user.email >/dev/null 2>&1 || export GIT_AUTHOR_EMAIL=noreply@anthropic.com GIT_COMMITTER_EMAIL=noreply@anthropic.com
    git fetch -q origin "+refs/heads/$TAK:refs/remotes/origin/$TAK" >/dev/null 2>&1
    ouder="$(git rev-parse -q --verify "refs/remotes/origin/$TAK" 2>/dev/null || true)"
    blob="$(git hash-object -w "$bestand")" || return 1
    boom="$(printf '100644 blob %s\tgetuige.jsonl\n' "$blob" | git mktree)" || return 1
    if [ -n "$ouder" ] && [ "$(git rev-parse "$ouder^{tree}")" = "$boom" ]; then
        return 0  # er is niets bijgekomen
    fi
    regels="$(wc -l < "$bestand" | tr -d ' ')"
    commit="$(printf 'Getuige van live op papier: %s regels\n\n%s\n' "$regels" "$VOET" | git commit-tree "$boom" ${ouder:+-p "$ouder"})" || return 1
    for wacht in $PUSH_PAUZES; do
        sleep "$wacht"
        if git push -q origin "$commit:refs/heads/$TAK" >/dev/null 2>&1; then
            echo "De getuige staat op GitHub ($regels regels)."
            return 0
        fi
    done
    echo "LET OP: de getuige is niet naar GitHub gestuurd: de push lukte niet"
    return 1
}

# Geweigerd (2) of een andere run bezig (6): dan heeft deze run niets aangeraakt en valt er niets te sturen.
if [ "$code" -ne 2 ] && [ "$code" -ne 6 ]; then
    if ! stuur_getuige && [ "$code" -eq 0 ]; then
        code=7
    fi
fi

sleep "$UITLOOP"
echo "Exitcode $code."
exit "$code"
