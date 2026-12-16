# Source last in .bashrc, after any client functions.
[[ $- == *i* && ${HC_TERMINAL_ID-} && ${HC_SCOPE-} && ${HC_TERMINAL_SOCKET-} ]] || return 0
[[ ${HERDR_RECOVERY_DISABLE-} != 1 && ! ${__core_recovery_loaded-} ]] || return 0
if alias claude &>/dev/null || alias codex &>/dev/null; then
    printf '%s\n' 'Core recovery needs commands or functions, not claude/codex aliases.' >&2
    return 0
fi
[[ $(ps -o sid= -p "$$") -eq $$ ]] || return 0
__core_recovery_loaded=1
__core_recovery=${BASH_SOURCE[0]%/*}/recovery.py

# Preserve the machine's functions (including proxy selection and launch defaults).
# Only function definitions from this shell go through eval, never saved data.
if declare -F claude >/dev/null; then
    eval "__core_$(declare -f claude)"
else
    __core_claude() { command claude "$@"; }
fi
if declare -F codex >/dev/null; then
    eval "__core_$(declare -f codex)"
else
    __core_codex() { command codex "$@"; }
fi

__core_run() {
    if [[ $BASHPID != "$$" || ! -t 0 || ! -t 1 || ${HERDR_RECOVERY_DISABLE-} == 1 ]]; then
        "__core_$1" "${@:2}"
        return
    fi
    local fd observer status=0
    # Keep the real client in the foreground. Only a return to this shell
    # disarms recovery; EOF from losing the whole terminal does not.
    exec {fd}> >(exec python3 -I "$__core_recovery" watch "$$" "$1")
    observer=$!
    "__core_$1" "${@:2}" || status=$?
    printf 'returned\n' >&"$fd"
    exec {fd}>&-
    wait "$observer" || :
    return "$status"
}
claude() { __core_run claude "$@"; }
codex() { __core_run codex "$@"; }

__core_recover() {
    [[ ${__core_first_prompt-} ]] || return 0
    unset __core_first_prompt
    local -a args
    mapfile -d '' -t args < <(python3 -I "$__core_recovery" recover "$$")
    (( ${#args[@]} )) || return 0
    builtin cd -- "${args[0]}" || return 1
    "${args[@]:1}"
}
# Bash enables job control after .bashrc. Starting earlier makes the client
# share the shell's process group, so Core sees a shell and clears its status.
if [[ ${BASH_EXECUTION_STRING-} == *'"$1" __resume "$2"'* ]]; then
    # Core execs a fresh interactive Bash after its native client returns.
    export HERDR_NATIVE_SCOPE=$HC_SCOPE
elif [[ ! ${BASH_EXECUTION_STRING-} ]]; then
    __core_first_prompt=1
    PROMPT_COMMAND+=(__core_recover)
fi
