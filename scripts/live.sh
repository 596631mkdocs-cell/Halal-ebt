#!/usr/bin/env bash
# De dagelijkse run van live op papier, zoals een geplande taak hem start.
#
#     VOET="<de regels waarmee een commit van deze sessie eindigt>" \
#     LIVE_GETUIGE_TAK="<de tak waarop deze sessie mag schrijven>" bash scripts/live.sh
#
# Het script doet vier dingen, in deze volgorde:
#   1. het zorgt dat de SDK van Anthropic er is (alleen nodig als er een vraag uitgaat);
#   2. het draait de run, en zolang die meldt dat er nog iets open staat, probeert het
#      het na een pauze opnieuw: een dagkaars die nog niet vastligt of een storing is
#      meestal binnen het uur voorbij;
#   3. het stuurt de getuige als commit naar GitHub, naar de tak die de sessie meegaf:
#      het moment waarop GitHub die commit ontving, is het bewijs van het tijdstip van de
#      besluiten. De commit bevat alleen ``getuige.jsonl`` en heeft de vorige commit van
#      de getuige als ouder, ook als die op een andere tak staat;
#   4. het wacht tot de bestanden op de gedeelde schijf staan.
#
# Wat het afdrukt bevat geen koers en geen besluit: alleen aantallen, meldingen en de
# vingerafdruk van de getuige.
#
# Exitcodes: die van de run (0 klaar, 1 er staat nog iets open, 2 geweigerd, 4 de
# bestanden horen niet bij elkaar, 5 een fout in de opzet, 6 er draait al een run, 8
# klaar maar er is een dag verloren gegaan), en 7 als de run klaar is maar de getuige
# niet op GitHub staat. Alleen bij 0 is er niets om naar te kijken.
set -u

cd "$(dirname "$0")/.." || exit 5

PY="${PYTHON:-python3}"
DATA="${LIVE_DATA:-/mnt/project-files/halal-ebt/data-live/}"
STAAT="${LIVE_STAAT:-/mnt/project-files/halal-ebt/duel/live/}"
NASPELEN="${LIVE_NASPELEN:-/mnt/project-files/halal-ebt/duel/naspelen/}"
PAUZES="${LIVE_PAUZES:-600 1200 1800}"  # seconden tot de volgende poging, zolang er nog iets open staat
UITLOOP="${LIVE_UITLOOP:-15}"           # seconden wachten aan het eind: de gedeelde schijf schrijft met vertraging
TAK="${LIVE_GETUIGE_TAK:-}"             # de tak op GitHub waarop de sessie van deze run mag schrijven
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
    local bestand="${STAAT%/}/getuige.jsonl" stand="${STAAT%/}/getuige-gestuurd.txt"
    local vorige="" vorige_blob="" vorige_tak="" ouder="" blob boom commit regels wacht
    [ -s "$bestand" ] || return 0
    blob="$(git hash-object -w "$bestand")" || return 1
    if [ -s "$stand" ]; then
        read -r vorige vorige_blob vorige_tak < "$stand" || true
    fi
    [ "$blob" != "$vorige_blob" ] || return 0  # er is niets bijgekomen sinds de vorige commit
    regels="$(wc -l < "$bestand" | tr -d ' ')"
    echo "De getuige telt $regels regels (vingerafdruk van het bestand: $blob)."
    if [ -z "${VOET:-}" ]; then
        echo "LET OP: de getuige is niet naar GitHub gestuurd: de regels voor het eind van de commit (VOET) ontbreken"
        return 1
    fi
    if [ -z "$TAK" ] || ! git check-ref-format "refs/heads/$TAK" >/dev/null 2>&1; then
        echo "LET OP: de getuige is niet naar GitHub gestuurd: de tak waarop deze sessie mag schrijven (LIVE_GETUIGE_TAK) ontbreekt"
        return 1
    fi
    git config user.name >/dev/null 2>&1 || export GIT_AUTHOR_NAME=Claude GIT_COMMITTER_NAME=Claude
    git config user.email >/dev/null 2>&1 || export GIT_AUTHOR_EMAIL=noreply@anthropic.com GIT_COMMITTER_EMAIL=noreply@anthropic.com
    # De vorige commit van de getuige wordt de ouder, als hij nog op te halen is: dan vormen de commits zelf ook een
    # keten, op welke tak ze ook staan. Wat in het bestand met de stand staat, is alleen een aanwijzing.
    if [[ "$vorige" =~ ^[0-9a-f]{40,64}$ ]] && git check-ref-format "refs/heads/$vorige_tak" >/dev/null 2>&1; then
        git fetch -q origin "refs/heads/$vorige_tak" >/dev/null 2>&1 || git fetch -q origin "$vorige" >/dev/null 2>&1
        if git cat-file -e "$vorige^{commit}" 2>/dev/null; then
            ouder="$vorige"
        fi
    fi
    boom="$(printf '100644 blob %s\tgetuige.jsonl\n' "$blob" | git mktree)" || return 1
    commit="$(printf 'Getuige van live op papier: %s regels\n\n%s\n' "$regels" "$VOET" | git commit-tree "$boom" ${ouder:+-p "$ouder"})" || return 1
    for wacht in $PUSH_PAUZES; do
        sleep "$wacht"
        if git push -q origin "$commit:refs/heads/$TAK" >/dev/null 2>&1; then
            echo "De getuige staat op GitHub: commit $commit op tak $TAK."
            printf '%s %s %s\n' "$commit" "$blob" "$TAK" > "$stand.nieuw" 2>/dev/null && mv -f "$stand.nieuw" "$stand" 2>/dev/null
            return 0
        fi
    done
    echo "LET OP: de getuige is niet naar GitHub gestuurd: de push lukte niet"
    return 1
}

# Draait er al een run (6), dan is die met de map bezig en stuurt hij zelf. Na een weigering (2) heeft deze run niets
# aangeraakt, maar wat een eerdere run niet kon sturen, gaat nu alsnog.
if [ "$code" -ne 6 ]; then
    if ! stuur_getuige && [ "$code" -eq 0 ]; then
        code=7
    fi
fi

sleep "$UITLOOP"
echo "Exitcode $code."
exit "$code"
