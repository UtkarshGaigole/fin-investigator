#!/bin/bash
# run_gen.sh NAME [generate_answers options...]  -> eval/answers/NAME/, logs in eval/experiments_g/logs/gen_NAME*.log
cd "$(dirname "$0")/../.."   # repo root; all paths below are relative to it
G=eval/experiments_g          # scripts, config, logs
S=$G/work                     # scratch: base/processed = copy of data/processed, work_* = per-run copies
PY=.venv/Scripts/python.exe
name=$1; shift
for m in $(ollama ps | awk 'NR>1{print $1}'); do ollama stop "$m"; done
sleep 3
[ -d "$S/work_gen" ] || cp -r "$S/base/processed" "$S/work_gen"
( while true; do { date +%T; ollama ps | tail -n +2; nvidia-smi --query-gpu=memory.used --format=csv,noheader; } >> "$G/logs/gen_${name}_ps.log"; sleep 20; done ) &
SAMPLER=$!
echo "== $name start $(date +%T) $*" >> "$G/logs/part2.log"
"$PY" "$G/with_config.py" "$G/config_gen.yaml" scripts/generate_answers.py --out "$name" "$@" > "$G/logs/gen_${name}.log" 2>&1
echo "== $name exit $? $(date +%T)" >> "$G/logs/part2.log"
kill $SAMPLER
