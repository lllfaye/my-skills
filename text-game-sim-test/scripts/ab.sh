#!/bin/bash
# agent-browser 薄封装：S2 真实点击 / 读可见屏 / 截图
#
# 依赖：agent-browser 在 PATH 里（或设 TGSIM_AB 指向可执行文件）
# 先拿 session：
#   agent-browser session id --scope worktree --prefix tgsim
# 再导出：
#   export TGSIM_SESSION=<session id>
#
# 用法：
#   scripts/ab.sh obs                 # 打印 {"text": 可见文本, "buttons":[{t,d}]} JSON（只含可见 button）
#   scripts/ab.sh click "<文字前缀>"   # snapshot -i 找可见且未禁用的按钮，逐个试 @ref 点击直到成功
#   scripts/ab.sh shot /abs/path.png  # 截图（绝对路径）
#   scripts/ab.sh eval '<js>'         # 页内求值（原样转发给 agent-browser eval）
#
# 退出码：0 成功；3 找不到按钮 / 点击全失败；2 环境不对。
set -u
: "${TGSIM_SESSION:?请设置 TGSIM_SESSION（agent-browser --session 的值）}"
AB="${TGSIM_AB:-agent-browser}"
S="$TGSIM_SESSION"
if ! command -v "$AB" >/dev/null 2>&1; then
  echo "AB_NOT_FOUND: $AB（把 agent-browser 加进 PATH 或设 TGSIM_AB）" >&2
  exit 2
fi

case "${1:-}" in
  obs)
    "$AB" eval '(()=>{const bs=[...document.querySelectorAll("button")].filter(e=>e.offsetParent!==null).map(e=>({t:e.innerText.replace(/\s+/g," ").trim(),d:!!e.disabled})); return JSON.stringify({text:document.body.innerText.replace(/\n{2,}/g,"\n"), buttons:bs})})()' --session "$S"
    ;;
  click)
    prefix="${2:?用法: ab.sh click \"<按钮文字前缀>\"}"
    out=$("$AB" snapshot -i --session "$S" 2>&1)
    refs=$(printf '%s\n' "$out" | grep -F "button \"$prefix" | grep -v "disabled" | sed -E 's/.*\[ref=(e[0-9]+)\].*/\1/')
    if [ -z "$refs" ]; then echo "NO_BTN: $prefix"; exit 3; fi
    while IFS= read -r ref; do
      [ -n "$ref" ] || continue
      res=$("$AB" click "@$ref" --session "$S" 2>&1 | tail -1)
      case "$res" in
        *✓*|*Done*) echo "$res"; exit 0 ;;
      esac
    done <<< "$refs"
    echo "CLICK_FAILED: $prefix"; exit 3
    ;;
  shot)
    "$AB" screenshot "${2:?用法: ab.sh shot /abs/path.png}" --session "$S" 2>&1 | tail -1
    ;;
  eval)
    "$AB" eval "${2:?用法: ab.sh eval '<js>'}" --session "$S"
    ;;
  *)
    echo "用法: TGSIM_SESSION=<id> scripts/ab.sh obs|click <前缀>|shot <绝对路径>|eval <js>" >&2
    exit 2
    ;;
esac
