#!/bin/zsh
# Yedek tetikleyici: GitHub'ın zamanlayıcısı gecikirse (yeni depolarda olabiliyor) Mac açıkken bulutu başlatır.
# Son 70 dakikada hiç çalıştırma yoksa bir kez "cloud" çalıştırır; varsa hiçbir şey yapmaz.
export PATH="/opt/homebrew/bin:/usr/bin:/bin"
cd /Users/omerfarukiris/Claude/shorts/huzur || exit 0
h=$(TZ=Europe/Istanbul date +%H)
[ "$h" -lt 8 ] && exit 0
last=$(gh run list --limit 1 --json createdAt --jq '.[0].createdAt' 2>/dev/null) || exit 0
[ -z "$last" ] && exit 0
age=$(( $(date -u +%s) - $(date -u -j -f "%Y-%m-%dT%H:%M:%SZ" "$last" +%s) ))
if [ "$age" -gt 4200 ]; then
  gh workflow run otomasyon.yml >/dev/null 2>&1 && echo "$(date '+%F %T') yedek tetikleme (son çalıştırma ${age}s önce)" >> runs/huzur.log
fi
