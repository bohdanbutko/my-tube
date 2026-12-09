# shellcheck shell=bash
# Shared by the `install`, `test`, `check`, and `format` tasks. A project is a directory (at most two levels below the root) whose
# mise.toml defines the task itself: backend services, the frontend, a future mobile client, and so on.
# The root tasks only discover and call them, so a new project needs no change here.

# Every project: a directory (at most two levels below the root) that has a mise.toml of its own.
all_projects() {
  local file
  for file in ./*/mise.toml ./*/*/mise.toml; do
    [ -e "$file" ] && dirname "$file"
  done | sed 's#^\./##' | sort
}

projects_with_task() {
  grep -l "^\[tasks.$1\]" ./*/mise.toml ./*/*/mise.toml 2>/dev/null | xargs -n1 dirname | sed 's#^\./##' | sort
}

# run_in_projects <task> [project name...]: every project, or only the named ones. Goes on after a failure.
run_in_projects() {
  local task=$1
  shift
  local passed="" failed="" found="" dir name

  while read -r dir; do
    name=$(basename "$dir")
    if [ "$#" -gt 0 ] && ! printf '%s\n' "$@" | grep -qx "$name"; then
      continue
    fi
    found="$found $name"
    echo "=== $task: $dir"
    if (cd "$dir" && mise run "$task"); then
      passed="$passed $name"
    else
      failed="$failed $name"
    fi
  done < <(projects_with_task "$task")

  local wanted
  for wanted in "$@"; do
    case " $found " in
      *" $wanted "*) ;;
      *) echo "no project '$wanted' defines the task '$task'" >&2; failed="$failed $wanted" ;;
    esac
  done

  if [ -z "$found$failed" ]; then
    echo "no project defines the task '$task'" >&2
    return 1
  fi

  echo
  echo "=== $task summary"
  echo "passed:${passed:- none}"
  echo "failed:${failed:- none}"
  [ -z "$failed" ]
}
