#!/bin/bash
S="C:/Users/utkar/AppData/Local/Temp/claude/s/275109552995/scratchpad/g"
PY=/c/Courses/Projects/NLP/fin-investigator/.venv/Scripts/python.exe
cd /c/Courses/Projects/NLP/fin-investigator
P="Represent this sentence for searching relevant passages: "
run() { name=$1; shift; W="$S/work_$name"; rm -rf "$W"; cp -r "$S/base/processed" "$W"
  echo "== $name start $(date +%T)" >> "$S/logs/part1.log"
  "$PY" "$S/code/exp_retrieval.py" "$@" "$W" > "$S/logs/$name.log" 2>&1 || true; }
# argument order: mode WORK ...  -> handled below
r() { name=$1; mode=$2; shift 2; W="$S/work_$name"; rm -rf "$W"; cp -r "$S/base/processed" "$W"
  echo "== $name start $(date +%T)" >> "$S/logs/part1.log"
  "$PY" "$S/code/exp_retrieval.py" "$mode" "$W" "$@" > "$S/logs/$name.log" 2>&1
  echo "== $name exit $? $(date +%T)" >> "$S/logs/part1.log"; }
r chunk250 chunk 250 50
r chunk150 chunk 150 30
r chunk400 chunk 400 80
r emb_small embed BAAI/bge-small-en-v1.5 "$P"
r emb_base embed BAAI/bge-base-en-v1.5 "$P"
r emb_minilm embed sentence-transformers/all-MiniLM-L6-v2 ""
echo "== part1 done $(date +%T)" >> "$S/logs/part1.log"
