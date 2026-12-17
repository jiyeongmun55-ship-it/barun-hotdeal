#!/usr/bin/env bash
# 바른핫딜 배포 스크립트
#   1) 공개 저장소가 없으면 만든다   2) 커밋해서 올린다
#   3) GitHub Pages 를 main 브랜치 / 경로로 켠다   4) 사이트가 200 으로 뜰 때까지 확인한다
#
# 사용법:  bash deploy.sh
set -euo pipefail

OWNER="jiyeongmun55-ship-it"
REPO="barun-hotdeal"
BRANCH="main"
SITE="https://${OWNER}.github.io/${REPO}/"
GIT_NAME="jiyeongmun55-ship-it"
GIT_EMAIL="364055079+jiyeongmun55-ship-it@users.noreply.github.com"

cd "$(dirname "$0")"

echo "== 1. 저장소 확인"
if gh repo view "${OWNER}/${REPO}" >/dev/null 2>&1; then
  echo "   이미 있습니다: ${OWNER}/${REPO}"
else
  echo "   새로 만듭니다…"
  if ! create_log=$(gh repo create "${OWNER}/${REPO}" --public \
      --description "바른핫딜 — 오늘의 쿠팡 핫딜 모음 (쿠팡 파트너스)" 2>&1); then
    echo "${create_log}" >&2
    cat >&2 <<'MSG'
!! 저장소를 만들 권한이 없습니다. 둘 중 하나가 필요합니다.
   1) Pickle 앱 → GitHub 연결 설정에서 저장소 만들기(새 저장소) 권한을 켜기
   2) GitHub(github.com/new)에서 public 저장소 barun-hotdeal 을 직접 만들기
   그 뒤 이 스크립트를 다시 실행하면 남은 단계(푸시·Pages·확인)를 진행합니다.
MSG
    exit 3
  fi
fi

echo "== 2. 커밋과 푸시"
if [ ! -d .git ]; then
  git init -q
  git branch -M "${BRANCH}"
fi
git config user.name "${GIT_NAME}"
git config user.email "${GIT_EMAIL}"
if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "https://github.com/${OWNER}/${REPO}.git"
fi
git add -A
if ! git diff --cached --quiet; then
  git commit -q -m "feat: 바른핫딜 공개 페이지"
fi
# 공개 저장소 커밋 기록에 개인 메일이 남지 않았는지 확인
if git log --pretty='%ae%n%ce' | grep -qiE 'gmail\.com|naver\.com|daum\.net|hotmail\.com'; then
  echo "!! 커밋 기록에 개인 메일이 있습니다. push 를 멈춥니다." >&2
  git log -3 --pretty='%h %an <%ae>' >&2
  exit 1
fi

push_log=$(mktemp)
if git push -u origin "${BRANCH}" 2>"$push_log"; then
  cat "$push_log"
else
  cat "$push_log" >&2
  if grep -qi 'workflow' "$push_log"; then
    echo "   워크플로 파일을 올릴 권한이 없습니다. 자동 갱신 없이 올립니다." >&2
    mkdir -p .disabled
    mv .github/workflows .disabled/workflows 2>/dev/null || true
    git add -A && git commit -q -m "chore: 워크플로 권한 없음 — 자동 갱신 제외" || true
    git push -u origin "${BRANCH}"
    echo "!! 매시간 자동 갱신은 꺼진 상태입니다. Actions 권한을 켜면 .disabled/workflows 를 되돌려 올리세요." >&2
  else
    echo "!! 푸시가 거부되었습니다. 위 메시지를 확인하세요." >&2
    exit 1
  fi
fi
rm -f "$push_log"

echo "== 3. GitHub Pages 확인"
if gh api "repos/${OWNER}/${REPO}/pages" --jq '.source.branch + " " + .source.path' 2>/dev/null | grep -q .; then
  echo "   이미 켜져 있습니다: $(gh api "repos/${OWNER}/${REPO}/pages" --jq '.source.branch + " " + .source.path')"
else
  # 권한이 없으면 403 이 납니다. 그때는 저장소 Settings → Pages 에서 직접 켜면 됩니다.
  if gh api -X POST "repos/${OWNER}/${REPO}/pages" \
      -f "source[branch]=${BRANCH}" -f "source[path]=/" >/dev/null 2>&1; then
    echo "   켰습니다 (${BRANCH} / 루트)."
  else
    echo "!! Pages 를 켤 권한이 없습니다. github.com/${OWNER}/${REPO}/settings/pages 에서" >&2
    echo "   Source: Deploy from a branch → ${BRANCH} → / (root) → Save 로 한 번만 켜주세요." >&2
  fi
fi

echo "== 4. 배포 확인"
for i in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "${SITE}" || true)
  body=$(curl -s "${SITE}" 2>/dev/null | head -c 400 || true)
  if [ "$code" = "200" ] && printf '%s' "$body" | grep -q '바른핫딜'; then
    echo "   완료! ${SITE} (HTTP ${code})"
    exit 0
  fi
  echo "   대기 중… (${i}/40, HTTP ${code})"
  sleep 15
done

echo "!! 10분 안에 200 이 확인되지 않았습니다. Actions 탭의 'pages build and deployment' 로그를 확인하세요." >&2
gh api "repos/${OWNER}/${REPO}/pages/builds/latest" --jq '.status, .error.message' 2>/dev/null || true
exit 1
