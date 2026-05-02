# GitHub MCP + AI Asistan

Acik kaynak LLM (Groq Llama) ile GitHub API'sine sohbet ederek erisim. Iki bagimsiz arayuz:

1. **`chat_app.py`** — Streamlit web arayuzu, Groq Llama, 19 GitHub tool (onerilen)
2. **`server.py`** — Claude Desktop / Cursor / herhangi bir MCP istemcisi icin yerel MCP server

Her ikisi de ayni `tokens.json` dosyasini paylasir.

---

## Mimari

```
┌─────────────────────────────┐         ┌─────────────────────────────┐
│  Streamlit (chat_app.py)    │         │  MCP Client (Claude Desktop) │
│  → Groq API (Llama)         │         │  → server.py (stdio)         │
│  → GitHub API (httpx)       │         │  → GitHub API (httpx)        │
└─────────────────────────────┘         └─────────────────────────────┘
              │                                       │
              └───────────────┬───────────────────────┘
                              ▼
                       tokens.json
                  (paylasilan GitHub PAT)
```

---

## Kurulum

```powershell
git clone https://github.com/<KULLANICI>/<REPO>.git
cd <REPO>
python -m venv venv
.\venv\Scripts\Activate.ps1   # Windows PowerShell
# Mac/Linux: source venv/bin/activate

pip install -r requirements.txt

cp .env.example .env
# .env dosyasini ac, GROQ_API_KEY'i gir
```

### Groq API key alma

1. https://console.groq.com/keys adresine git
2. **Create API Key** -> kopyala
3. `.env` dosyasinda `GROQ_API_KEY=` satirina yapistir
4. Ucretsiz katmanda Llama 3.3 70B + tool calling dahil

### GitHub PAT alma

1. https://github.com/settings/tokens/new
2. Note: `MCP Test`, Expiration: `7 days`, Scope: `repo`
3. **Generate token** -> `ghp_...` kopyala
4. Streamlit sidebar'inda "Token gir" alanina yapistir VEYA `tokens.json`'a `{"github_token": "ghp_..."}` formatinda kaydet

---

## Kullanim 1: Streamlit web arayuzu (onerilen)

```powershell
.\venv\Scripts\Activate.ps1
streamlit run chat_app.py
```

Tarayicida acilir: http://localhost:8501

### Ornek sorular

- "Repolarimi listele, kac tane var?"
- "MirLeonAI organizasyonundaki en yildizli 5 repoyu bul"
- "fastapi/fastapi'nin son 5 release'i ne?"
- "modelcontextprotocol/python-sdk'in README'sini ozetle"
- "fastapi/fastapi PR #15472'nin diff'ini goster"
- "fazliefe'nin actigi tum issue'lari bul"
- "fastapi/fastapi'de test workflow'unun son run'lari basarili mi?"

### Mevcut tool'lar (19 adet)

**Repo & kullanici bilgisi:**
- `list_my_repos` — kendi repolarin
- `get_user_info` — herhangi bir kullanicinin profili
- `get_repo` — belirli bir repo bilgisi
- `list_my_orgs` — uyesi oldugun org'lar
- `list_starred_repos` — yildizladiklarin

**Repo icerigi:**
- `get_repo_readme` — README oku
- `get_file_content` — herhangi bir dosyayi oku
- `list_repo_contents` — klasor/dosya listesi
- `get_repo_languages` — dil dagilimi (byte cinsinden)
- `list_repo_releases` — release notlari

**Issue & PR:**
- `list_repo_issues` — issue listesi
- `list_repo_pulls` — PR listesi
- `get_pr_diff` — PR'in unified diff'i
- `list_repo_commits` — son commit'ler

**Actions:**
- `list_repo_workflows` — workflow listesi
- `get_workflow_runs` — son run'lar

**Arama:**
- `search_repos` — global repo arama
- `search_code` — global kod arama
- `search_issues` — global issue/PR arama

### Model secimi

Sidebar'dan Groq'un destekledigi farkli modeller arasinda gecis yapabilirsin:

- `llama-3.3-70b-versatile` (varsayilan, en iyi tool calling)
- `llama-3.1-8b-instant` (hizli, daha az dogru)
- `qwen/qwen3-32b`
- `openai/gpt-oss-120b`
- `openai/gpt-oss-20b`

---

## Kullanim 2: MCP server (Claude Desktop)

```powershell
python server.py   # tek basina test icin
```

Tarayicida `http://127.0.0.1:8765/save` -> token yapistir -> "Token kaydedildi"

### Claude Desktop config

Config dosyasi:
- **Mac:** `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows (Microsoft Store sürümü):** `%LOCALAPPDATA%\Packages\AnthropicClaude_*\LocalCache\Roaming\Claude\claude_desktop_config.json`
- **Windows (klasik kurulum):** `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "github-demo": {
      "command": "C:\\TAM\\YOL\\github-mcp\\venv\\Scripts\\python.exe",
      "args": ["C:\\TAM\\YOL\\github-mcp\\server.py"]
    }
  }
}
```

Tam yollari bulmak (PowerShell):
```powershell
"$pwd\venv\Scripts\python.exe"
"$pwd\server.py"
```

Config kaydettikten sonra Claude Desktop'i **tamamen** kapat (tray dahil) ve tekrar ac.

### MCP server tool'lari (sadece 2)

- `connect_github` — token kayit sayfasini acar
- `list_my_repos` — son guncellenen 10 repo

> Not: MCP server minimal birakildi (ogrenme amacli). Asil yetenek `chat_app.py`'da.

---

## Sorun giderme

**`.env` bulunamadi**
- `cp .env.example .env` yap, GROQ_API_KEY'i gir.

**Groq API 401**
- Key gecersiz veya sona ermis. https://console.groq.com/keys'den yeni al.

**GitHub API 401**
- Token gecersiz. `tokens.json` sil veya sidebar'dan yeni token gir.

**Port 8501 already in use**
- Onceki Streamlit hala calisiyor. `streamlit run chat_app.py --server.port 8502` ile farkli port.

**Port 8765 already in use**
- Onceki `server.py` hala calisiyor.

**`tool call validation failed: expected integer, but got string`**
- Schema'da `["integer", "string"]` ile coerce ediliyor; `_INT_PARAMS` listesinden kontrol et.

---

## Guvenlik

- `tokens.json` ve `.env` `.gitignore`'da — git'e **kesinlikle** eklenmemeli
- API key'leri **paylasma** (Groq, GitHub PAT, vb)
- Groq Free tier rate limit'leri vardir — overuse durumunda `429` alirsin
- GitHub PAT icin minimum scope (`repo`) ve kisa expiration (`7 days`) onerilir
- FastAPI sadece `127.0.0.1` dinler — disaridan erisim yok
- Token gecersizlestiginde (`401`) `tokens.json` otomatik silinir

---

## Stack

- **LLM**: Groq (Llama 3.3 70B + alternatives)
- **UI**: Streamlit
- **MCP**: `mcp` (Anthropic Python SDK)
- **HTTP**: httpx
- **Token form**: FastAPI + uvicorn
- **Env**: python-dotenv
- **API client**: openai (Groq OpenAI-uyumlu endpoint)
