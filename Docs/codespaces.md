# Testing in GitHub Codespaces

Use a codespace to test a PR branch or `release/1.0` without installing anything locally, and without a staging slot on prod-mac. The short version is in the README ("Test a PR in GitHub Codespaces"). This page covers the details. Config: `.devcontainer/` (PR #224).

## 1. Create a codespace
1. Open the branch on GitHub, then click **Code → Codespaces → Create codespace on <branch>**. The 4-core machine is selected automatically.
2. Wait for the first create: **about 5–8 min** (an estimate, not yet measured in a real codespace). A restart takes **about 1 min**.
3. Open the forwarded **5173** URL (`https://<codespace>-5173.app.github.dev`) from the **Ports** tab.

## 2. How requests flow (only port 5173 is used)
The browser talks only to the forwarded **5173** URL. The Vite dev server proxies `/api`, `/admin`, `/static` and `/media` to the backend inside the codespace. Ports **8000** (backend) and **5001** (AI) stay **private**, and you don't need to set `VITE_API_URL` to an 8000 URL.

| Port | Service | Visibility |
|---|---|---|
| 5173 | Frontend (Vite) + proxy | forwarded and opened in the browser |
| 8000 | Django API | private, reached through the proxy |
| 5001 | AI service | private, called only by the backend |

## 3. Secrets (all optional)
Go to repo **Settings → Secrets and variables → Codespaces → New repository secret**.

| Secret | Without it |
|---|---|
| `GROQ_API_KEY` | The AI replies that it's unavailable (AI `/health` returns 503, which is expected) |
| `TAVILY_API_KEY` | No web research |
| `GOOGLE_CLIENT_ID` | No Google sign-in |
| `DEALFLOW_TEST_PASSWORD` | The `qa` password is generated (see §4) |

Secrets are never committed. A secret added **after** a codespace exists takes effect only after you **rebuild or restart** that codespace (Command Palette → *Codespaces: Rebuild Container*, or stop and start it).

## 4. Test user
A `qa` admin user is created during setup. Sign in to Django admin at `/admin/`. Its password is the `DEALFLOW_TEST_PASSWORD` secret; if that isn't set, a password is generated into `.devcontainer/.test-password` inside the codespace (`cat .devcontainer/.test-password`).

## 5. Google Sign-In
Each codespace has its own URL. In Google Cloud Console → Credentials → your OAuth client, add `https://<codespace>-5173.app.github.dev` under **Authorized JavaScript origins**, then wait a few minutes for it to take effect. There is **no** DEBUG-only test login; it hasn't been built. Without the origin, use the `qa` user in `/admin/`. See [auth/google-sign-in.md](auth/google-sign-in.md).

## 6. Quota (stay in the free tier)
- The free personal plan includes **120 core-hours/month**, which is **about 30 h** on a 4-core machine, plus 15 GB of storage.
- Set **Default idle timeout = 30 min** at github.com/settings/codespaces. It's a per-user setting, not a repo setting.
- **Stop** a codespace when you pause, and **delete** it when the PR is done, because stopped codespaces still use storage.
- Don't enable paid usage without the client's approval.

## 7. Logs and troubleshooting
```bash
docker compose -f docker-compose.yml -f .devcontainer/compose.codespaces.yml logs -f
docker compose -f docker-compose.yml -f .devcontainer/compose.codespaces.yml ps
```
| Symptom | Check |
|---|---|
| A secret isn't picked up | Rebuild or restart the codespace (§3) |
| Google button error "origin not allowed" | Add this codespace's 5173 URL as an origin (§5) |
| AI `/health` returns 503 | `GROQ_API_KEY` isn't set; this is expected |
| The 8000 URL shows a GitHub sign-in page or 400 Bad Request (DisallowedHost) | Port 8000 is private and not meant for the browser; use only the 5173 URL (§2) |
