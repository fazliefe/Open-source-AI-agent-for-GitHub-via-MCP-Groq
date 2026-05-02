"""
GitHub MCP Server — URL modu öğrenme projesi
─────────────────────────────────────────────
İki tool sunar:
  1) connect_github: URL modu ile GitHub token alma sayfasını açar
  2) list_my_repos:  Saklanan token'la repoları listeler
"""

import json
import threading
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from mcp.server.fastmcp import FastMCP, Context
from mcp.server.session import ServerSession

# ═══════════════════════════════════════════════════════════════
# 1) TOKEN DEPOSU — basit JSON dosyası
# ═══════════════════════════════════════════════════════════════
TOKEN_FILE = Path(__file__).parent / "tokens.json"


def save_token(token: str) -> None:
    TOKEN_FILE.write_text(json.dumps({"github_token": token}))


def load_token() -> str | None:
    if not TOKEN_FILE.exists():
        return None
    data = json.loads(TOKEN_FILE.read_text())
    return data.get("github_token")


# ═══════════════════════════════════════════════════════════════
# 2) MİNİ WEB SERVER — token sayfasını sunar (FastAPI)
# Port 8765'te çalışır, kullanıcı buraya token yapıştırır
# ═══════════════════════════════════════════════════════════════
web_app = FastAPI()


@web_app.get("/save", response_class=HTMLResponse)
async def token_form():
    """Kullanıcının token yapıştıracağı HTML form"""
    return """
    <html>
      <head>
        <title>GitHub Token Yapıştır</title>
        <style>
          body { font-family: sans-serif; max-width: 500px; margin: 50px auto; padding: 20px; }
          h1 { color: #24292e; }
          input { width: 100%; padding: 10px; font-size: 14px; box-sizing: border-box; }
          button { padding: 10px 20px; background: #2ea44f; color: white; border: none; cursor: pointer; margin-top: 10px; }
          .info { background: #f6f8fa; padding: 15px; border-radius: 6px; margin: 20px 0; }
        </style>
      </head>
      <body>
        <h1>GitHub Token Yapistir</h1>
        <div class="info">
          <strong>Adimlar:</strong>
          <ol>
            <li>Yeni sekmede <a href="https://github.com/settings/tokens/new?scopes=repo&description=MCP%20Test" target="_blank">github.com/settings/tokens/new</a> adresine git</li>
            <li>"Generate token" butonuna bas</li>
            <li>Cikan token'i (ghp_... ile baslayan) kopyala</li>
            <li>Asagiya yapistir ve "Kaydet"e bas</li>
          </ol>
        </div>
        <form action="/save" method="post">
          <label>Token:</label>
          <input type="password" name="token" placeholder="ghp_..." required />
          <button type="submit">Kaydet</button>
        </form>
      </body>
    </html>
    """


@web_app.post("/save")
async def save_token_endpoint(request: Request):
    """Form gönderildiğinde token'ı dosyaya yaz"""
    form = await request.form()
    token = form.get("token", "").strip()
    if not token:
        return HTMLResponse("<h1>Token bos olamaz</h1><a href='/save'>Geri don</a>")
    if not token.startswith("ghp_") and not token.startswith("github_pat_"):
        return HTMLResponse("<h1>Gecersiz token formati</h1><a href='/save'>Geri don</a>")
    save_token(token)
    return HTMLResponse("""
        <html><body style='font-family: sans-serif; text-align: center; padding: 50px;'>
          <h1>Token kaydedildi</h1>
          <p>Bu sekmeyi kapatabilirsin. Claude'a geri don.</p>
        </body></html>
    """)


def run_web_server():
    """FastAPI'yi ayrı bir thread'de çalıştır"""
    uvicorn.run(web_app, host="127.0.0.1", port=8765, log_level="error")


# ═══════════════════════════════════════════════════════════════
# 3) MCP SERVER — Claude ile konuşan kısım
# ═══════════════════════════════════════════════════════════════
mcp = FastMCP("github-demo")


@mcp.tool()
async def connect_github(ctx: Context[ServerSession, None]) -> str:
    """
    GitHub'a bağlanmak için token alma sayfasını açar.
    Henüz bağlanmadıysan önce bunu çağır.
    """
    if load_token():
        return "GitHub'a zaten baglisin. list_my_repos ile repolarini listeleyebilirsin."

    save_url = "http://127.0.0.1:8765/save"

    # ctx.elicit_url her client'ta desteklenmiyor — fallback olarak URL'i metin döndür
    try:
        await ctx.elicit_url(
            message="GitHub'a baglanmak icin tarayicida token olusturup yapistirman gerekiyor.",
            url=save_url,
        )
        if load_token():
            return "Baglanti basarili. Artik list_my_repos kullanabilirsin."
        return "Token henuz kaydedilmedi. Tarayicidaki adimlari bitirip tekrar dene."
    except Exception:
        return (
            f"Su adresi tarayicida ac: {save_url}\n\n"
            f"Token'i yapistirip kaydettikten sonra tekrar 'repolarimi listele' de."
        )


@mcp.tool()
async def list_my_repos() -> str:
    """
    GitHub repolarını listeler.
    Önce connect_github ile bağlanmış olmalısın.
    """
    token = load_token()
    if not token:
        return "Once 'connect_github' tool'unu cagir, GitHub'a baglan."

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }

    async with httpx.AsyncClient() as client:
        response = await client.get(
            "https://api.github.com/user/repos",
            headers=headers,
            params={"per_page": 10, "sort": "updated"},
        )

    if response.status_code == 401:
        TOKEN_FILE.unlink(missing_ok=True)
        return "Token gecersiz. Tekrar 'connect_github' cagir."

    if response.status_code != 200:
        return f"GitHub hatasi: {response.status_code}"

    repos = response.json()
    if not repos:
        return "Hic repon yok."

    lines = [f"Son guncellenen {len(repos)} repon:\n"]
    for repo in repos:
        name = repo["full_name"]
        desc = repo.get("description") or "(aciklama yok)"
        stars = repo["stargazers_count"]
        lines.append(f"- {name} (stars: {stars})\n  {desc}")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# 4) BAŞLAT — Web server'ı thread'de, MCP'yi ana thread'de
# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    web_thread = threading.Thread(target=run_web_server, daemon=True)
    web_thread.start()

    mcp.run(transport="stdio")
