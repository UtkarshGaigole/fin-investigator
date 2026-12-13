#!/bin/bash
# run_gen.sh NAME [generate_answers options...]  -> eval/answers/NAME/, logs in $S/logs/gen_NAME*.log
S="C:/Users/utkar/AppData/Local/Temp/claude/s/275109552995/scratchpad/g"
PY=/c/Courses/Projects/NLP/fin-investigator/.venv/Scripts/python.exe
cd /c/Courses/Projects/NLP/fin-investigator
name=$1; shift
for m in $(ollama ps | awk 'NR>1{print $1}'); do ollama stop "$m"; done
sleep 3
[ -d "$S/work_gen" ] || cp -r "$S/base/processed" "$S/work_gen"
( while true; do { date +%T; ollama ps | tail -n +2; nvidia-smi --query-gpu=memory.used --format=csv,noheader; } >> "$S/logs/gen_${name}_ps.log"; sleep 20; done ) &
SAMPLER=$!
echo "== $name start $(date +%T) $*" >> "$S/logs/part2.log"
"$PY" "$S/code/with_config.py" "$S/gen/config_gen.yaml" scripts/generate_answers.py --out "$name" "$@" > "$S/logs/gen_${name}.log" 2>&1
echo "== $name exit $? $(date +%T)" >> "$S/logs/part2.log"
kill $SAMPLER
