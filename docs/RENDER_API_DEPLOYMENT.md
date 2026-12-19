# Render API deployment configuration

The FastAPI application is located at `api/app/main.py`; it is not at the repository root. Configure the Render API web service with one of these consistent configurations.

## Recommended: repository root as the service root

- **Root Directory:** leave blank (repository root)
- **Build Command:** `pip install -r api/requirements.txt`
- **Start Command:** `PYTHONPATH=api uvicorn app.main:app --host 0.0.0.0 --port $PORT`

The `PYTHONPATH=api` setting is essential when the working directory is the repository root. It makes the `api/app` package importable as `app.main`. The application adds the repository `src` directory to its own import path for shared `kfi` modules.

The repository Procfile has also been aligned with this start command. If the Render dashboard has an explicit Start Command, that dashboard value takes precedence; update it to the command above.

## Alternative: set API as service root

If **Root Directory** is set to `api`, use:

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

Do not combine the API root directory with `PYTHONPATH=api`, because that would point to a nested `api/api` path.

## Verify after deployment

1. Confirm the startup logs show Uvicorn completing application startup rather than an import error.
2. Open `https://<your-api-host>/health`.
3. Open `https://<your-api-host>/ready` and inspect any schema/authentication requirements.
4. Confirm the frontend's API base URL points to this API host.

Do not place database credentials or service-role keys in build arguments or source control. This configuration fixes module discovery; it does not apply database migrations or validate external provider/payment integrations.
