# Deploying to Render (free)

## 1. Push to GitHub
Create an empty **private** repository on github.com (no README), then in this folder run:

```
git init
git add .
git commit -m "PageSpeed Bulk Tester"
git branch -M main
git remote add origin https://github.com/<your-account>/<repo-name>.git
git push -u origin main
```

`.gitignore` keeps `config.json` (your API key), `runs/` and `.venv/` out of GitHub.
Check that `git status` doesn't list them before committing.

## 2. Create the service on Render
1. Sign up at https://render.com with your GitHub account.
2. Click **New -> Blueprint**, pick the repository, and click **Connect**.
3. Render reads `render.yaml` and asks for two values:
   - `PSI_API_KEY`: your Google PageSpeed API key
   - `APP_PASSWORD`: the password you and the MD will use
4. Click **Apply**. The first build takes a few minutes. The link appears at the top
   (e.g. `https://devminds-psi-tool.onrender.com`).

## Updating
Push to GitHub (`git add .`, `git commit -m "..."`, `git push`) and Render redeploys automatically.
To change the password or key: Render dashboard -> the service -> **Environment**.

## Free plan limits
- Sleeps after 15 minutes without visitors. The first visit then takes about 30-60 seconds.
- Saved runs are deleted whenever the service restarts or redeploys. **Download the ZIP when a run finishes.**
- Keep the browser tab open during a run. Closing every tab for more than 15 minutes lets the server sleep and stops the run.
