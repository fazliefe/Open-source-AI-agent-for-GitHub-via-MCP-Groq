"""
GitHub Asistan — Streamlit + Groq (Llama) + GitHub API

Profesyonel chat arayuzu:
  - Sidebar'da GitHub token yonetimi + model secimi
  - Groq uzerinden Llama modeline tool-calling
  - GitHub API'sine genis erisim (repo, issue, commit, search, readme, user)
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

TOKEN_FILE = ROOT / "tokens.json"
GITHUB_API = "https://api.github.com"

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_BASE_URL = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
DEFAULT_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")

AVAILABLE_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "qwen/qwen3-32b",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
]

SYSTEM_PROMPT = (
    "Sen GitHub konusunda uzman bir asistansin. Kullanicinin sorularina cevap verirken "
    "elindeki tool'lari kullanarak GitHub API'den gercek veri cek. Cevaplarini Turkce ver, "
    "kisa ve net ol. Repo isimlerini, sayilari ve linkleri belirtmeye ozen goster. "
    "Eger token yoksa kullaniciya sidebar'dan token girmesi gerektigini soyle."
)


# ─────────────────────────────────────────────────────────────
# Token yonetimi
# ─────────────────────────────────────────────────────────────
def load_token() -> str | None:
    if not TOKEN_FILE.exists():
        return None
    try:
        return json.loads(TOKEN_FILE.read_text()).get("github_token")
    except Exception:
        return None


def save_token(token: str) -> None:
    TOKEN_FILE.write_text(json.dumps({"github_token": token}))


def delete_token() -> None:
    TOKEN_FILE.unlink(missing_ok=True)


def gh_headers() -> dict[str, str]:
    token = load_token()
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


# ─────────────────────────────────────────────────────────────
# GitHub tool implementasyonlari
# ─────────────────────────────────────────────────────────────
def _get(path: str, params: dict | None = None, accept: str | None = None, raw: bool = False) -> Any:
    headers = gh_headers()
    if accept:
        headers["Accept"] = accept
    with httpx.Client(timeout=20.0) as client:
        r = client.get(f"{GITHUB_API}{path}", headers=headers, params=params)
    if r.status_code == 401:
        delete_token()
        return {"error": "Token gecersiz veya silindi. Sidebar'dan tekrar gir."}
    if r.status_code == 404:
        return {"error": "Bulunamadi (404)"}
    if r.status_code == 403:
        rate_remaining = r.headers.get("X-RateLimit-Remaining")
        if rate_remaining == "0":
            return {"error": "GitHub rate limit asildi. Bir sure bekle."}
        return {"error": f"Yetki hatasi (403): {r.text[:200]}"}
    if r.status_code >= 400:
        return {"error": f"GitHub API hatasi: {r.status_code} — {r.text[:200]}"}
    if raw:
        return r.text
    return r.json()


def tool_list_my_repos(per_page: int = 10, sort: str = "updated") -> Any:
    if not load_token():
        return {"error": "Token yok. Sidebar'dan GitHub token gir."}
    repos = _get("/user/repos", {"per_page": per_page, "sort": sort})
    if isinstance(repos, dict) and "error" in repos:
        return repos
    return [
        {
            "full_name": r["full_name"],
            "description": r.get("description"),
            "stars": r["stargazers_count"],
            "language": r.get("language"),
            "updated_at": r["updated_at"],
            "url": r["html_url"],
            "private": r["private"],
        }
        for r in repos
    ]


def tool_get_user_info(username: str | None = None) -> Any:
    if username:
        return _get(f"/users/{username}")
    if not load_token():
        return {"error": "Kendi bilgini almak icin token gerekli."}
    return _get("/user")


def tool_get_repo(owner: str, name: str) -> Any:
    return _get(f"/repos/{owner}/{name}")


def tool_list_repo_issues(owner: str, name: str, state: str = "open", per_page: int = 10) -> Any:
    issues = _get(f"/repos/{owner}/{name}/issues", {"state": state, "per_page": per_page})
    if isinstance(issues, dict) and "error" in issues:
        return issues
    return [
        {
            "number": i["number"],
            "title": i["title"],
            "state": i["state"],
            "user": i["user"]["login"] if i.get("user") else None,
            "comments": i["comments"],
            "url": i["html_url"],
            "is_pull_request": "pull_request" in i,
        }
        for i in issues
    ]


def tool_list_repo_commits(owner: str, name: str, per_page: int = 10) -> Any:
    commits = _get(f"/repos/{owner}/{name}/commits", {"per_page": per_page})
    if isinstance(commits, dict) and "error" in commits:
        return commits
    return [
        {
            "sha": c["sha"][:7],
            "message": c["commit"]["message"].split("\n")[0],
            "author": c["commit"]["author"]["name"],
            "date": c["commit"]["author"]["date"],
            "url": c["html_url"],
        }
        for c in commits
    ]


def tool_search_repos(query: str, per_page: int = 10) -> Any:
    result = _get("/search/repositories", {"q": query, "per_page": per_page, "sort": "stars"})
    if isinstance(result, dict) and "error" in result:
        return result
    items = result.get("items", []) if isinstance(result, dict) else []
    return [
        {
            "full_name": r["full_name"],
            "description": r.get("description"),
            "stars": r["stargazers_count"],
            "language": r.get("language"),
            "url": r["html_url"],
        }
        for r in items
    ]


def tool_get_repo_readme(owner: str, name: str) -> Any:
    import base64
    data = _get(f"/repos/{owner}/{name}/readme")
    if isinstance(data, dict) and "error" in data:
        return data
    try:
        content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        return {"path": data["path"], "content": content[:5000]}
    except Exception as e:
        return {"error": f"README decode hatasi: {e}"}


def tool_list_repo_pulls(owner: str, name: str, state: str = "open", per_page: int = 10) -> Any:
    pulls = _get(f"/repos/{owner}/{name}/pulls", {"state": state, "per_page": per_page, "sort": "updated", "direction": "desc"})
    if isinstance(pulls, dict) and "error" in pulls:
        return pulls
    return [
        {
            "number": p["number"],
            "title": p["title"],
            "state": p["state"],
            "user": p["user"]["login"] if p.get("user") else None,
            "draft": p.get("draft", False),
            "head": p["head"]["ref"],
            "base": p["base"]["ref"],
            "url": p["html_url"],
            "updated_at": p["updated_at"],
        }
        for p in pulls
    ]


def tool_get_pr_diff(owner: str, name: str, number: int, max_chars: int = 8000) -> Any:
    diff = _get(f"/repos/{owner}/{name}/pulls/{number}", accept="application/vnd.github.diff", raw=True)
    if isinstance(diff, dict) and "error" in diff:
        return diff
    truncated = len(diff) > max_chars
    return {
        "number": number,
        "diff": diff[:max_chars],
        "truncated": truncated,
        "total_chars": len(diff),
    }


def tool_get_file_content(owner: str, name: str, path: str, ref: str | None = None, max_chars: int = 8000) -> Any:
    import base64
    params = {"ref": ref} if ref else None
    data = _get(f"/repos/{owner}/{name}/contents/{path}", params=params)
    if isinstance(data, dict) and "error" in data:
        return data
    if isinstance(data, list):
        return {"error": f"'{path}' bir klasor; list_repo_contents kullan."}
    if data.get("encoding") != "base64":
        return {"error": f"Beklenmeyen encoding: {data.get('encoding')}"}
    try:
        content = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        return {
            "path": data["path"],
            "size": data["size"],
            "content": content[:max_chars],
            "truncated": len(content) > max_chars,
        }
    except Exception as e:
        return {"error": f"Decode hatasi: {e}"}


def tool_list_repo_contents(owner: str, name: str, path: str = "", ref: str | None = None) -> Any:
    params = {"ref": ref} if ref else None
    data = _get(f"/repos/{owner}/{name}/contents/{path}", params=params)
    if isinstance(data, dict) and "error" in data:
        return data
    if isinstance(data, dict):
        return {"error": f"'{path}' klasor degil, dosya. get_file_content kullan."}
    return [
        {"name": item["name"], "path": item["path"], "type": item["type"], "size": item.get("size", 0)}
        for item in data
    ]


def tool_list_repo_releases(owner: str, name: str, per_page: int = 10) -> Any:
    releases = _get(f"/repos/{owner}/{name}/releases", {"per_page": per_page})
    if isinstance(releases, dict) and "error" in releases:
        return releases
    return [
        {
            "tag": r["tag_name"],
            "name": r.get("name") or r["tag_name"],
            "draft": r["draft"],
            "prerelease": r["prerelease"],
            "published_at": r.get("published_at"),
            "body": (r.get("body") or "")[:1500],
            "url": r["html_url"],
        }
        for r in releases
    ]


def tool_get_repo_languages(owner: str, name: str) -> Any:
    """Dil isim → byte sayisi sozlugu doner. Pie/bar chart icin ideal."""
    return _get(f"/repos/{owner}/{name}/languages")


def tool_list_repo_workflows(owner: str, name: str) -> Any:
    data = _get(f"/repos/{owner}/{name}/actions/workflows")
    if isinstance(data, dict) and "error" in data:
        return data
    workflows = data.get("workflows", []) if isinstance(data, dict) else []
    return [
        {"id": w["id"], "name": w["name"], "path": w["path"], "state": w["state"]}
        for w in workflows
    ]


def tool_get_workflow_runs(owner: str, name: str, workflow_id: int | str | None = None, per_page: int = 10) -> Any:
    if workflow_id:
        path = f"/repos/{owner}/{name}/actions/workflows/{workflow_id}/runs"
    else:
        path = f"/repos/{owner}/{name}/actions/runs"
    data = _get(path, {"per_page": per_page})
    if isinstance(data, dict) and "error" in data:
        return data
    runs = data.get("workflow_runs", []) if isinstance(data, dict) else []
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "status": r["status"],
            "conclusion": r["conclusion"],
            "branch": r["head_branch"],
            "event": r["event"],
            "created_at": r["created_at"],
            "url": r["html_url"],
        }
        for r in runs
    ]


def tool_search_code(query: str, per_page: int = 10) -> Any:
    """Kod araması. Örn: 'addClass repo:jquery/jquery' veya 'def calculate language:python'."""
    result = _get("/search/code", {"q": query, "per_page": per_page})
    if isinstance(result, dict) and "error" in result:
        return result
    items = result.get("items", []) if isinstance(result, dict) else []
    return [
        {
            "name": i["name"],
            "path": i["path"],
            "repo": i["repository"]["full_name"],
            "url": i["html_url"],
        }
        for i in items
    ]


def tool_search_issues(query: str, per_page: int = 10) -> Any:
    """Issue/PR araması. Örn: 'is:open author:fazliefe' veya 'repo:fastapi/fastapi label:bug'."""
    result = _get("/search/issues", {"q": query, "per_page": per_page})
    if isinstance(result, dict) and "error" in result:
        return result
    items = result.get("items", []) if isinstance(result, dict) else []
    return [
        {
            "number": i["number"],
            "title": i["title"],
            "state": i["state"],
            "repo": i["repository_url"].replace("https://api.github.com/repos/", ""),
            "is_pull_request": "pull_request" in i,
            "comments": i["comments"],
            "url": i["html_url"],
        }
        for i in items
    ]


def tool_list_my_orgs() -> Any:
    if not load_token():
        return {"error": "Token yok."}
    orgs = _get("/user/orgs")
    if isinstance(orgs, dict) and "error" in orgs:
        return orgs
    return [
        {"login": o["login"], "url": f"https://github.com/{o['login']}", "description": o.get("description")}
        for o in orgs
    ]


def tool_list_starred_repos(username: str | None = None, per_page: int = 10) -> Any:
    path = f"/users/{username}/starred" if username else "/user/starred"
    if not username and not load_token():
        return {"error": "Kendi starred icin token gerekli, ya da username ver."}
    repos = _get(path, {"per_page": per_page})
    if isinstance(repos, dict) and "error" in repos:
        return repos
    return [
        {
            "full_name": r["full_name"],
            "description": r.get("description"),
            "stars": r["stargazers_count"],
            "language": r.get("language"),
            "url": r["html_url"],
        }
        for r in repos
    ]


TOOL_REGISTRY = {
    "list_my_repos": tool_list_my_repos,
    "get_user_info": tool_get_user_info,
    "get_repo": tool_get_repo,
    "list_repo_issues": tool_list_repo_issues,
    "list_repo_commits": tool_list_repo_commits,
    "search_repos": tool_search_repos,
    "get_repo_readme": tool_get_repo_readme,
    "list_repo_pulls": tool_list_repo_pulls,
    "get_pr_diff": tool_get_pr_diff,
    "get_file_content": tool_get_file_content,
    "list_repo_contents": tool_list_repo_contents,
    "list_repo_releases": tool_list_repo_releases,
    "get_repo_languages": tool_get_repo_languages,
    "list_repo_workflows": tool_list_repo_workflows,
    "get_workflow_runs": tool_get_workflow_runs,
    "search_code": tool_search_code,
    "search_issues": tool_search_issues,
    "list_my_orgs": tool_list_my_orgs,
    "list_starred_repos": tool_list_starred_repos,
}


# ─────────────────────────────────────────────────────────────
# Groq (OpenAI-uyumlu) icin tool sema'lari
# ─────────────────────────────────────────────────────────────
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "list_my_repos",
            "description": "Giris yapmis kullanicinin GitHub repolarini listeler.",
            "parameters": {
                "type": "object",
                "properties": {
                    "per_page": {"type": ["integer", "string"], "description": "Kac repo donsun (default 10)", "default": 10},
                    "sort": {"type": "string", "enum": ["updated", "created", "pushed", "full_name"], "default": "updated"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_user_info",
            "description": "Bir GitHub kullanicisinin profil bilgilerini getirir. username verilmezse giris yapmis kullanicinin bilgisi.",
            "parameters": {
                "type": "object",
                "properties": {"username": {"type": "string", "description": "GitHub kullanici adi (opsiyonel)"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_repo",
            "description": "Belirli bir repo hakkinda detayli bilgi getirir (yildiz, fork, dil, aciklama, vb).",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string", "description": "Repo sahibinin kullanici/org adi"},
                    "name": {"type": "string", "description": "Repo adi"},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_repo_issues",
            "description": "Bir repo'nun issue'larini listeler (PR'lar dahil).",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                    "state": {"type": "string", "enum": ["open", "closed", "all"], "default": "open"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_repo_commits",
            "description": "Bir repo'nun son commit'lerini listeler.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_repos",
            "description": "GitHub'da repo arar (yildiz sayisina gore siralar).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Arama sorgusu (orn: 'language:python machine learning')"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_repo_readme",
            "description": "Bir repo'nun README dosyasinin icerigini getirir (ilk 5000 karakter).",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_repo_pulls",
            "description": "Bir repo'nun pull request'lerini listeler.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                    "state": {"type": "string", "enum": ["open", "closed", "all"], "default": "open"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_pr_diff",
            "description": "Bir PR'in unified diff'ini getirir (kod degisikliklerini gormek icin).",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                    "number": {"type": ["integer", "string"], "description": "PR numarasi"},
                },
                "required": ["owner", "name", "number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_file_content",
            "description": "Repo'daki bir dosyanin icerigini okur.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                    "path": {"type": "string", "description": "Dosya yolu (orn: src/main.py)"},
                    "ref": {"type": "string", "description": "Branch/tag/commit (opsiyonel, default main)"},
                },
                "required": ["owner", "name", "path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_repo_contents",
            "description": "Repo'daki bir klasorun dosya/klasor listesini doner. path bos birakilirsa kok dizin.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                    "path": {"type": "string", "description": "Klasor yolu (default kok)", "default": ""},
                    "ref": {"type": "string", "description": "Branch/tag/commit (opsiyonel)"},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_repo_releases",
            "description": "Repo'nun release'lerini ve release notlarini listeler.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_repo_languages",
            "description": "Repo'da kullanilan programlama dillerini ve byte dagilimlarini doner.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_repo_workflows",
            "description": "Repo'daki GitHub Actions workflow'larini listeler.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_workflow_runs",
            "description": "GitHub Actions run'larini listeler. workflow_id verilmezse tum run'lar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "name": {"type": "string"},
                    "workflow_id": {"type": ["integer", "string"], "description": "Workflow ID (opsiyonel)"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
                "required": ["owner", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": "GitHub kod araması. Örn query: 'addClass repo:jquery/jquery' veya 'def calculate language:python'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_issues",
            "description": "Issue/PR araması. Örn query: 'is:open author:fazliefe' veya 'repo:fastapi/fastapi label:bug'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_my_orgs",
            "description": "Giris yapmis kullanicinin uyesi oldugu organizasyonlari listeler.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_starred_repos",
            "description": "Bir kullanicinin yildizladigi repolar. username verilmezse giris yapmis kullanici.",
            "parameters": {
                "type": "object",
                "properties": {
                    "username": {"type": "string", "description": "GitHub kullanici adi (opsiyonel)"},
                    "per_page": {"type": ["integer", "string"], "default": 10},
                },
            },
        },
    },
]


_INT_PARAMS = {"per_page", "number", "workflow_id"}


def _coerce_args(arguments: dict) -> dict:
    """Llama bazen int beklenen yere string yolluyor — burada coerce ediyoruz."""
    out = {}
    for k, v in arguments.items():
        if k in _INT_PARAMS and isinstance(v, str):
            try:
                out[k] = int(v)
                continue
            except ValueError:
                pass
        out[k] = v
    return out


def execute_tool(name: str, arguments: dict) -> str:
    fn = TOOL_REGISTRY.get(name)
    if not fn:
        return json.dumps({"error": f"Bilinmeyen tool: {name}"})
    try:
        result = fn(**_coerce_args(arguments))
        return json.dumps(result, ensure_ascii=False, default=str)
    except TypeError as e:
        return json.dumps({"error": f"Argument hatasi: {e}"})
    except Exception as e:
        return json.dumps({"error": f"Tool calisma hatasi: {e}"})


# ─────────────────────────────────────────────────────────────
# Streamlit UI
# ─────────────────────────────────────────────────────────────
st.set_page_config(page_title="GitHub Asistan", page_icon="🐙", layout="wide")

st.markdown(
    """
    <style>
    .stChatMessage { padding: 0.5rem 1rem; }
    .tool-badge {
        display: inline-block; padding: 2px 8px; border-radius: 12px;
        background: #1f6feb; color: white; font-size: 11px; margin-right: 4px;
    }
    .stApp header { background: transparent; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🐙 GitHub Asistan")
st.caption("Llama (Groq) + GitHub API ile guclendi")

# ── Sidebar ───────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Ayarlar")

    # API key check
    if not GROQ_API_KEY:
        st.error("❌ GROQ_API_KEY bulunamadi (.env dosyasini kontrol et)")
        st.stop()
    else:
        st.success("✅ Groq API key yuklendi")

    # Model selection
    model = st.selectbox(
        "Model",
        AVAILABLE_MODELS,
        index=AVAILABLE_MODELS.index(DEFAULT_MODEL) if DEFAULT_MODEL in AVAILABLE_MODELS else 0,
    )

    st.divider()
    st.subheader("🔑 GitHub Token")

    current_token = load_token()
    if current_token:
        st.success(f"✅ Kayitli ({current_token[:8]}…{current_token[-4:]})")
        if st.button("🗑️ Token'i sil", use_container_width=True):
            delete_token()
            st.rerun()
    else:
        st.warning("⚠️ Token yok")
        new_token = st.text_input(
            "Token gir",
            type="password",
            placeholder="ghp_... veya github_pat_...",
            label_visibility="collapsed",
        )
        if st.button("💾 Kaydet", type="primary", use_container_width=True) and new_token:
            t = new_token.strip()
            if not (t.startswith("ghp_") or t.startswith("github_pat_")):
                st.error("Gecersiz token formati")
            else:
                save_token(t)
                st.rerun()

        st.markdown(
            "[Token al →](https://github.com/settings/tokens/new?scopes=repo&description=GitHub%20Asistan)",
            help="scope: repo yeterli",
        )

    st.divider()
    st.subheader("🛠️ Tool'lar")
    for t in TOOLS_SCHEMA:
        st.caption(f"• `{t['function']['name']}`")

    st.divider()
    if st.button("🧹 Sohbeti temizle", use_container_width=True):
        st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        st.rerun()

# ── Chat state ────────────────────────────────────────────────
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

# Display history (skip system + tool messages)
for msg in st.session_state.messages:
    if msg["role"] == "user":
        with st.chat_message("user", avatar="👤"):
            st.markdown(msg["content"])
    elif msg["role"] == "assistant" and msg.get("content"):
        with st.chat_message("assistant", avatar="🤖"):
            st.markdown(msg["content"])

# ── Input ─────────────────────────────────────────────────────
prompt = st.chat_input("GitHub hakkinda bir sey sor (orn: 'repolarimi listele')")

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="👤"):
        st.markdown(prompt)

    client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)

    with st.chat_message("assistant", avatar="🤖"):
        placeholder = st.empty()
        tool_status = st.empty()

        max_iterations = 5
        for iteration in range(max_iterations):
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=st.session_state.messages,
                    tools=TOOLS_SCHEMA,
                    tool_choice="auto",
                    temperature=0.3,
                )
            except Exception as e:
                placeholder.error(f"Groq hatasi: {e}")
                break

            msg = response.choices[0].message

            if msg.tool_calls:
                # Persist assistant turn with tool_calls
                st.session_state.messages.append(
                    {
                        "role": "assistant",
                        "content": msg.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                            }
                            for tc in msg.tool_calls
                        ],
                    }
                )

                badges = " ".join(
                    f"<span class='tool-badge'>🔧 {tc.function.name}</span>" for tc in msg.tool_calls
                )
                tool_status.markdown(badges, unsafe_allow_html=True)

                for tc in msg.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    result = execute_tool(tc.function.name, args)
                    st.session_state.messages.append(
                        {"role": "tool", "tool_call_id": tc.id, "content": result}
                    )
                continue

            # Final assistant message
            final_text = msg.content or "(bos cevap)"
            st.session_state.messages.append({"role": "assistant", "content": final_text})
            placeholder.markdown(final_text)
            tool_status.empty()
            break
        else:
            placeholder.warning("Max iterasyon sinirina ulasildi.")
