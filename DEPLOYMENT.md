# Deployment and submission checklist

## One hosted service

1. Create a new **public** GitHub repository after the brief unlock time. Check that the organizer permits redistribution of any supplied data. The ZIP intentionally excludes credentials and Git history. Review the staged files before pushing.

```bash
git init -b main
git add .
git status --short
git commit -m "Build Twiggy commerce, MCP tools and Genie"
git remote add origin https://github.com/YOUR_USERNAME/YOUR_NEW_REPO.git
git push -u origin main
```

2. Create an empty PostgreSQL database. Copy its private connection string to the hosting provider's secret settings. A managed connection URL with SSL is suitable.
3. Use a Docker web service built from the repository Dockerfile. It builds React and serves the frontend and API together on the platform's PORT. Use one instance and one worker for the demo. Set the health check to /health. Choose an always-on instance for grading if needed.
4. In hosting settings, set APP_ENV to production, PUBLIC_URL and FRONTEND_URL to the final HTTPS origin, DATABASE_URL to the private PostgreSQL URL, and JWT_SECRET to a persistent random secret. Keep MCP_SERVER_URL blank to use the local loopback. Use EVAL_TOKEN_ENABLED=true only on the isolated grading instance. Configure GEMINI_API_KEY and a supported LLM_MODEL for Gemini. Leave VITE_API_URL blank for the single-service build.
5. Use a fresh database and DATA_DIR=twiggy_genie_v1. The Docker build downloads the checksum-pinned archive. Keep the resulting image private unless redistribution is permitted. Verify that /health reports twiggy-v1, 120 restaurants and 3,000 dishes. Never put secrets in frontend variables or the repository.
6. Check /health, /docs, the deployed UI and the remote MCP client. Ensure that the reverse proxy preserves Authorization, the public Host, streaming responses and POST /mcp without redirects.

```bash
python -m scripts.mcp_smoke --url https://YOUR_BACKEND --city Delhi
python -m evals.run --url https://YOUR_BACKEND --file twiggy_genie_v1/intents.json --output evals/hosted-results.json
```

For separate frontend hosting, use web as the project root, npm ci followed by npm run build and dist as the output directory. Set VITE_API_URL to the HTTPS backend origin during the Vite build. Configure FRONTEND_URL on the backend to match the frontend origin exactly.

## Final checks

- Record the live browser URL, public repository URL, base API URL and exact /mcp URL in the submission.
- Compare the hosted evaluation with the in-process results in the README. Save hosted measurements separately. Case 5 is expected to exit with a failure because of its conflicting constraints.
- Verify a second user cannot see the first user's cart or track their order. Confirm expired and repeated approvals fail.
- Try the browser with a guest and a registered user. Check streaming, a quantity change, high-value confirmation, group sharing and cancellation.
- Confirm no .env, saved tokens, development database, chat messages or private organizer files are staged.
- Keep the grading endpoint reachable for evaluators. Disable it after evaluation.

## Walkthrough talking points

**Why is confirmation outside the model?** The transactional server checks the user, deadline and exact cart revision. It consumes the confirmation as part of the order commit. The concurrency test submits five simultaneous requests and expects a single order.

**When does Genie ask?** It acts on one clear, reversible intent. If a cart edit could refer to two dishes it asks which dish to change. A purchase requires a preview and explicit approval. Large purchases have an additional acknowledgement.

**What failed during development?** The initial v1 run returned a Chicken Kathi Roll for chicken biryani because the restaurant name supplied the word “biryani”. Requiring food terms to match a single dish or cuisine corrected case 15. Case 5 still fails its high-value expectation because the profile budget is ₹400. Show the separate two-approval test in scripts/check_official.py.
