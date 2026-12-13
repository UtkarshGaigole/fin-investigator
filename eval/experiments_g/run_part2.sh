#!/bin/bash
G="C:/Users/utkar/AppData/Local/Temp/claude/s/275109552995/scratchpad/g/code/run_gen.sh"
bash "$G" g_qwen3_4b_baseline_rerun
bash "$G" g_qwen3_4b_k4 --top-k 4
bash "$G" g_qwen3_4b_k12 --top-k 12
bash "$G" g_qwen3_4b_ctx4096 --num-ctx 4096
bash "$G" g_qwen3_1.7b --model qwen3:1.7b
bash "$G" g_qwen3_8b --model qwen3:8b
for m in $(ollama ps | awk 'NR>1{print $1}'); do ollama stop "$m"; done
echo "== part2 done $(date +%T)" >> "C:/Users/utkar/AppData/Local/Temp/claude/s/275109552995/scratchpad/g/logs/part2.log"
