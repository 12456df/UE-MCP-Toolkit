import os
import json
import sys
from typing import Optional

# Set to True (or UE_AGENT_DEBUG=1) to see the exact commands being run
DEBUG = os.environ.get("UE_AGENT_DEBUG", "").lower() in ("1", "true", "yes")

_CORE_DIR = os.path.dirname(__file__)
_TOOL_DIR = os.path.dirname(_CORE_DIR)
CONFIG_FILE = os.path.join(_TOOL_DIR, "config.json")

# These get set by _load_config() or configure()
UE_EDITOR = ""
PROJECT = ""

# When set, overrides config.json's active_project for DB name / MCP display (cwd/env discovery).
_EFFECTIVE_PROJECT_NAME: Optional[str] = None
# True if UNREAL_AGENT_UPROJECT / UNREAL_AGENT_PROJECT_ROOT fixed the project for this process.
_ENV_PROJECT_LOCK = False


def _norm_project_path(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _pick_uproject_in_directory(directory: str) -> Optional[str]:
    """Return path to a .uproject in this directory only (non-recursive)."""
    if not directory or not os.path.isdir(directory):
        return None
    try:
        names = [f for f in os.listdir(directory) if f.endswith(".uproject")]
    except OSError:
        return None
    if not names:
        return None
    if len(names) == 1:
        return os.path.join(directory, names[0])
    folder = os.path.basename(os.path.normpath(directory))
    preferred = f"{folder}.uproject"
    if preferred in names:
        return os.path.join(directory, preferred)
    if DEBUG:
        print(
            f"[DEBUG] Multiple .uproject in {directory}; using {names[0]!r}",
            file=sys.stderr,
        )
    return os.path.join(directory, sorted(names)[0])


def _find_uproject_walk_up(start_dir: str, max_parents: int) -> Optional[str]:
    cur = os.path.abspath(start_dir)
    for _ in range(max(1, max_parents + 1)):
        hit = _pick_uproject_in_directory(cur)
        if hit:
            return hit
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def _engine_path_for_uproject(uproject_path: str, config: dict) -> str:
    """Prefer engine_path from a matching projects{} entry, else detect."""
    projects = config.get("projects", {}) if config else {}
    target = _norm_project_path(uproject_path)
    for _, pc in projects.items():
        pp = pc.get("project_path", "")
        if pp and _norm_project_path(pp) == target:
            eng = pc.get("engine_path", "")
            if eng:
                return eng
            break
    return _detect_engine_path(uproject_path)


def _try_env_project() -> bool:
    """Resolve project from UNREAL_AGENT_UPROJECT or UNREAL_AGENT_PROJECT_ROOT."""
    global UE_EDITOR, PROJECT, _EFFECTIVE_PROJECT_NAME, _ENV_PROJECT_LOCK

    raw = os.environ.get("UNREAL_AGENT_UPROJECT", "").strip().strip('"')
    if raw:
        path = os.path.abspath(os.path.expanduser(raw))
        if os.path.isfile(path) and path.lower().endswith(".uproject"):
            PROJECT = path
            UE_EDITOR = _detect_engine_path(path)
            cfg = _read_config_dict()
            if cfg:
                UE_EDITOR = _engine_path_for_uproject(path, cfg) or UE_EDITOR
            _EFFECTIVE_PROJECT_NAME = os.path.splitext(os.path.basename(path))[0].lower()
            _ENV_PROJECT_LOCK = True
            return True

    root = os.environ.get("UNREAL_AGENT_PROJECT_ROOT", "").strip().strip('"')
    if root:
        root = os.path.abspath(os.path.expanduser(root))
        found = _pick_uproject_in_directory(root)
        if found:
            PROJECT = found
            cfg = _read_config_dict()
            UE_EDITOR = _engine_path_for_uproject(found, cfg or {})
            _EFFECTIVE_PROJECT_NAME = os.path.splitext(os.path.basename(found))[0].lower()
            _ENV_PROJECT_LOCK = True
            return True

    return False


def _read_config_dict() -> dict:
    if not os.path.exists(CONFIG_FILE):
        return {}
    try:
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _try_auto_discover_from_workspace(config: dict) -> None:
    """If tools.auto_discover_uproject, prefer .uproject under cwd (walk up)."""
    global UE_EDITOR, PROJECT, _EFFECTIVE_PROJECT_NAME

    if _ENV_PROJECT_LOCK:
        return

    tools_cfg = (config or {}).get("tools") or {}
    if not tools_cfg.get("auto_discover_uproject", False):
        return

    max_parents = int(tools_cfg.get("auto_discover_max_parents", 8))
    found = _find_uproject_walk_up(os.getcwd(), max_parents)
    if not found:
        return

    if PROJECT and os.path.exists(PROJECT):
        if _norm_project_path(PROJECT) == _norm_project_path(found):
            _EFFECTIVE_PROJECT_NAME = None
            return

    PROJECT = found
    UE_EDITOR = _engine_path_for_uproject(found, config or {})
    _EFFECTIVE_PROJECT_NAME = os.path.splitext(os.path.basename(found))[0].lower()
    if DEBUG:
        print(
            f"[DEBUG] auto_discover_uproject: using {found} (db key: {_EFFECTIVE_PROJECT_NAME})",
            file=sys.stderr,
        )


def _load_config():
    """Load configuration from config.json, or auto-detect project if none exists."""
    global UE_EDITOR, PROJECT, _EFFECTIVE_PROJECT_NAME, _ENV_PROJECT_LOCK

    _EFFECTIVE_PROJECT_NAME = None
    _ENV_PROJECT_LOCK = False

    if _try_env_project():
        return

    config: dict = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                config = json.load(f)

            active = config.get("active_project", "")
            projects = config.get("projects", {})

            if active and active in projects:
                proj_config = projects[active]
                PROJECT = proj_config.get("project_path", "")
                UE_EDITOR = proj_config.get("engine_path", "")

                if not (PROJECT and os.path.exists(PROJECT)):
                    PROJECT = ""
                    UE_EDITOR = ""

        except Exception as e:
            if DEBUG:
                print(f"[DEBUG] Failed to load config: {e}", file=sys.stderr)
            PROJECT = ""
            UE_EDITOR = ""

    if not PROJECT:
        _auto_detect_project()

    _try_auto_discover_from_workspace(config)


def _auto_detect_project():
    """Auto-detect .uproject file in parent directories of Tools folder."""
    global UE_EDITOR, PROJECT

    # Tools folder is typically at ProjectRoot/Tools/unreal_agent
    # _TOOL_DIR is unreal_agent, so look 2 levels up for .uproject
    tools_parent = os.path.dirname(_TOOL_DIR)  # Tools
    project_root = os.path.dirname(tools_parent)  # ProjectRoot

    uproject_files = (
        [f for f in os.listdir(project_root) if f.endswith(".uproject")]
        if os.path.exists(project_root)
        else []
    )

    if len(uproject_files) == 1:
        uproject_path = os.path.join(project_root, uproject_files[0])
        PROJECT = uproject_path
        UE_EDITOR = _detect_engine_path(uproject_path)
        _auto_create_config(uproject_path, UE_EDITOR)
    elif len(uproject_files) > 1 and DEBUG:
        print(
            f"[DEBUG] Multiple .uproject files found, cannot auto-detect: {uproject_files}",
            file=sys.stderr,
        )


def _auto_create_config(project_path: str, engine_path: str):
    if os.path.exists(CONFIG_FILE):
        return

    project_name = os.path.splitext(os.path.basename(project_path))[0].lower()

    config = {
        "active_project": project_name,
        "projects": {
            project_name: {"project_path": project_path, "engine_path": engine_path}
        },
        "tools": {"timeout_seconds": 120, "default_asset_path": "/Game"},
    }

    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f, indent=2)
        if DEBUG:
            print(
                f"[DEBUG] Auto-created config.json for {project_name}", file=sys.stderr
            )
    except Exception as e:
        if DEBUG:
            print(f"[DEBUG] Failed to auto-create config: {e}", file=sys.stderr)


def configure(
    project_path: str = None, engine_path: str = None, project_name: str = None
):
    global PROJECT, UE_EDITOR, _EFFECTIVE_PROJECT_NAME, _ENV_PROJECT_LOCK

    _EFFECTIVE_PROJECT_NAME = None
    _ENV_PROJECT_LOCK = False

    if project_name:
        if not os.path.exists(CONFIG_FILE):
            raise FileNotFoundError(f"Config not found: {CONFIG_FILE}")

        with open(CONFIG_FILE, "r") as f:
            config = json.load(f)

        projects = config.get("projects", {})
        if project_name not in projects:
            available = ", ".join(projects.keys())
            raise ValueError(
                f"Project '{project_name}' not in config. Available: {available}"
            )

        proj_config = projects[project_name]
        project_path = proj_config.get("project_path", "")
        engine_path = engine_path or proj_config.get("engine_path", "")

    if not project_path:
        raise ValueError("Either project_path or project_name is required")

    if not os.path.exists(project_path):
        raise FileNotFoundError(f"Project not found: {project_path}")

    PROJECT = project_path

    if engine_path:
        UE_EDITOR = engine_path
    elif not UE_EDITOR:
        UE_EDITOR = _detect_engine_path(project_path)


def set_active_project(project_name: str):
    global _EFFECTIVE_PROJECT_NAME, _ENV_PROJECT_LOCK

    if not os.path.exists(CONFIG_FILE):
        raise FileNotFoundError(f"Config not found: {CONFIG_FILE}")

    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)

    projects = config.get("projects", {})
    if project_name not in projects:
        available = ", ".join(projects.keys())
        raise ValueError(
            f"Project '{project_name}' not in config. Available: {available}"
        )

    config["active_project"] = project_name

    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)

    _EFFECTIVE_PROJECT_NAME = None
    _ENV_PROJECT_LOCK = False
    configure(project_name=project_name)


def _detect_engine_path(project_path: str) -> str:
    from unreal_agent.engine_detect import detect_engine_path

    return detect_engine_path(project_path)


def add_project(
    name: str, project_path: str, engine_path: str = None, set_active: bool = True
):
    global PROJECT, UE_EDITOR, _EFFECTIVE_PROJECT_NAME, _ENV_PROJECT_LOCK

    project_path = os.path.abspath(os.path.expanduser(project_path))

    if not os.path.exists(project_path):
        raise FileNotFoundError(f"Project not found: {project_path}")
    if not project_path.endswith(".uproject"):
        raise ValueError(f"Expected .uproject file, got: {project_path}")

    if not engine_path:
        engine_path = _detect_engine_path(project_path)

    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as f:
            config = json.load(f)
    else:
        config = {
            "active_project": "",
            "projects": {},
            "tools": {"timeout_seconds": 120, "default_asset_path": "/Game"},
        }

    config["projects"][name] = {
        "project_path": project_path,
        "engine_path": engine_path or "",
    }

    if set_active:
        config["active_project"] = name

    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)

    if set_active:
        PROJECT = project_path
        UE_EDITOR = engine_path or ""
        _EFFECTIVE_PROJECT_NAME = None
        _ENV_PROJECT_LOCK = False

    return {
        "name": name,
        "project_path": project_path,
        "engine_path": engine_path or "(not detected)",
        "active": set_active,
    }


def list_projects():
    if not os.path.exists(CONFIG_FILE):
        return {"active": None, "projects": {}}
    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)
    return {
        "active": config.get("active_project", ""),
        "projects": config.get("projects", {}),
    }


def get_config() -> dict:
    """Return raw config.json contents, or defaults when missing."""
    if not os.path.exists(CONFIG_FILE):
        return {"active_project": "", "projects": {}, "tools": {}}
    with open(CONFIG_FILE, "r") as f:
        return json.load(f)


def get_active_project_name() -> Optional[str]:
    if _EFFECTIVE_PROJECT_NAME:
        return _EFFECTIVE_PROJECT_NAME
    if not os.path.exists(CONFIG_FILE):
        return None
    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)
    return config.get("active_project") or None


def get_project_index_options(project_name: str = None) -> dict:
    if not os.path.exists(CONFIG_FILE):
        return {}
    if not project_name:
        project_name = get_active_project_name()
    if not project_name:
        return {}

    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)

    proj = config.get("projects", {}).get(project_name, {})
    return proj.get("index_options", {})


def set_project_index_options(options: dict, project_name: str = None):
    if not os.path.exists(CONFIG_FILE):
        return
    if not project_name:
        project_name = get_active_project_name()
    if not project_name:
        return

    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)

    proj = config.get("projects", {}).get(project_name)
    if proj is None:
        return

    existing = proj.get("index_options", {})
    for k, v in options.items():
        if v is None:
            existing.pop(k, None)
        else:
            existing[k] = v
    proj["index_options"] = existing

    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)


# Load config on module import
_load_config()
