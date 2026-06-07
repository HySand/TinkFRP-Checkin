# TinkFRP Check-in

Auto check-in script and GitHub Actions workflow for <https://frp.tinksp.com>.

## API

The current web app uses:

- `POST /api/v1/auth/login`
- `GET /api/v1/stats/overview`
- `POST /api/v1/user/checkin`

## Local Usage

Use username/password:

```bash
TINKFRP_USERNAME="your_username" TINKFRP_PASSWORD="your_password" python scripts/tinkfrp_checkin.py
```

`TINKFRP_TOKEN` is still supported as an optional fallback, but the workflow uses username/password.

## GitHub Actions

Add repository secrets in `Settings -> Secrets and variables -> Actions`:

- `TINKFRP_USERNAME`
- `TINKFRP_PASSWORD`

The workflow runs every day at 08:30 Asia/Shanghai and can also be started manually from the Actions tab.

## Optional Environment Variables

- `TINKFRP_BASE_URL`: defaults to `https://frp.tinksp.com`
- `TINKFRP_API_BASE`: defaults to `/api/v1`
