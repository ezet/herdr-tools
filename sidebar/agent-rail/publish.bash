# Sourced by the Claude status line. Publish only display values, never the whole input.
rail_publish() (
    umask 077
    local session origin common repo dir tmp
    session=$(printf '%s' "$input" | jq -r '.session_id // empty') || return
    [[ $session =~ ^[a-fA-F0-9-]{36}$ && ${HC_TERMINAL_ID:-} =~ ^t[a-z0-9]+$ ]] || return
    origin=$(printf '%s' "$input" | jq -r '.workspace.project_dir // .cwd // empty') || return
    common=$(git -C "$origin" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || common=
    repo=${origin##*/}
    case $common in
        */.git) repo=${common%/.git}; repo=${repo##*/} ;;
        ?*) repo=${common##*/}; repo=${repo%.git} ;;
    esac
    dir=${XDG_RUNTIME_DIR:-$HOME/.cache}/herdr-agent-rail
    mkdir -p "$dir" || return
    tmp=$(mktemp "$dir/.metrics.XXXXXXXX") || return
    trap 'rm -f -- "$tmp"' EXIT
    printf '%s' "$input" | jq -c --arg terminal "$HC_TERMINAL_ID" --arg model "${model:-}" --arg effort "${effort:-}" \
        --arg used "${ctx_used:-}" --arg max "${ctx_max:-}" --arg repo "$repo" '
        def fallback($v): if . == "" then ($v // "") else . end;
        . as $s | .context_window as $c | $c.current_usage as $u |
        {terminal:$terminal, repo:$repo, model:($model|fallback($s.model.display_name)),
         effort:($effort|fallback($s.effort.level)), max:($max|fallback($c.context_window_size)),
         used:($used|fallback(if $u then (($u.input_tokens // 0) + ($u.cache_read_input_tokens // 0) +
              ($u.cache_creation_input_tokens // 0)) else "" end))}' >"$tmp" &&
        mv -f -- "$tmp" "$dir/$session.json"
)
rail_publish >/dev/null 2>&1 || :
unset -f rail_publish
