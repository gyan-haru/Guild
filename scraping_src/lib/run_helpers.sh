#!/bin/bash

ensure_venv() {
    if [ ! -x "$VENV_DIR/bin/python3" ]; then
        echo "仮想環境が見つかりません。作成中..."
        mkdir -p "$(dirname "$VENV_DIR")"
        python3 -m venv "$VENV_DIR"
    fi

    PYTHON_BIN="$VENV_DIR/bin/python3"
    PIP_BIN="$VENV_DIR/bin/pip"
}

install_requirements() {
    local requirements_path="$DIR/requirements.txt"
    local stamp_path="$VENV_DIR/.requirements.sha256"
    local current_hash
    local previous_hash=""

    if command -v sha256sum >/dev/null 2>&1; then
        current_hash="$(sha256sum "$requirements_path" | awk '{print $1}')"
    else
        current_hash="$(shasum -a 256 "$requirements_path" | awk '{print $1}')"
    fi

    if [ -f "$stamp_path" ]; then
        previous_hash="$(cat "$stamp_path")"
    fi

    if [ "$current_hash" = "$previous_hash" ]; then
        echo "必要パッケージは最新です。インストールをスキップします..."
        return
    fi

    echo "必要パッケージをインストールします..."
    "$PIP_BIN" install -r "$requirements_path"
    printf '%s\n' "$current_hash" > "$stamp_path"
}

run_python_job() {
    local label="$1"
    local target="$2"
    shift 2
    local python_path="$DIR"
    if [ -n "${PYTHONPATH:-}" ]; then
        python_path="${python_path}:${PYTHONPATH}"
    fi

    echo
    echo "== ${label} =="
    case "$target" in
        *.py|*/*)
            if [ -f "$DIR/$target" ]; then
                PYTHONPATH="$python_path" "$PYTHON_BIN" "$DIR/$target" "$@"
            else
                local module_name="${target%.py}"
                module_name="${module_name#./}"
                module_name="${module_name//\//.}"
                PYTHONPATH="$python_path" "$PYTHON_BIN" -m "$module_name" "$@"
            fi
            ;;
        *)
            PYTHONPATH="$python_path" "$PYTHON_BIN" -m "$target" "$@"
            ;;
    esac
}

run_job_list() {
    local group_label="$1"
    shift

    echo
    echo "## ${group_label}"

    local job
    local label
    local script_path

    for job in "$@"; do
        label="${job%%|*}"
        script_path="${job#*|}"
        run_python_job "$label" "$script_path"
    done
}
