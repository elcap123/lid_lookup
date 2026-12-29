# Iodine Content Lookup

A simple Flask app for searching iodine content in common foods, with category browsing and a color-coded iodine level indicator to help users follow low-iodine diets.

## Data Attribution

Data source: U.S. Department of Agriculture, Agricultural Research Service (USDA-ARS); *USDA, FDA, and ODS-NIH Database for the Iodine Content of Common Foods*, Release 4.0 (2024). Downloaded from the USDA ARS Iodine page.

Source page: [USDA ARS Iodine](https://www.ars.usda.gov/northeast-area/beltsville-md-bhnrc/beltsville-human-nutrition-research-center/methods-and-application-of-food-composition-laboratory/mafcl-site-pages/iodine/)

Documentation: [IODINE Database Release 4.0 Documentation](https://www.ars.usda.gov/ARSUserFiles/80400535/Data/Iodine/IODINE_DATABASE_RELEASE_4_DOCUMENTATION.pdf)

## Local development

```bash
python -m pip install -r requirements-dev.txt
APP_ENV=development SESSION_COOKIE_SECURE=0 python app.py
```

The development server listens on port 5001. `python app.py` sets `APP_ENV=development` and `SESSION_COOKIE_SECURE=0` when those variables are unset, so a missing `SECRET_KEY` is allowed only for that local entry point.

Run tests with:

```bash
pytest
```

## Docker / production

Copy `.env.example` to `.env` and set a `SECRET_KEY` of at least 32 characters. Compose refuses to start if `SECRET_KEY` is missing:

```bash
docker compose up --build -d
```

The container publishes `127.0.0.1:5001` for the Cloudflare Tunnel.

### Environment variables

| Variable | Production | Local development |
| --- | --- | --- |
| `SECRET_KEY` | Required, at least 32 characters | Optional when `APP_ENV=development` or `FLASK_DEBUG=1` |
| `SESSION_COOKIE_SECURE` | `1` (also the app default outside development) | `0` so cookies work over HTTP |
| `APP_ENV` | Unset, or any value other than `development` | `development` |
| `FLASK_DEBUG` | Unset | `1` if you want the development secret fallback |

Session cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` unless local development opts out.

The app trusts one proxy hop (`X-Forwarded-Proto`) so HSTS is sent on HTTPS requests that arrive through the tunnel.

## Browser security headers

Every response includes:

- `Content-Security-Policy` allowing same-origin assets, a per-request script nonce, and Google Fonts (`fonts.googleapis.com` styles, `fonts.gstatic.com` font files)
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy` disabling camera, microphone, and geolocation
- `Strict-Transport-Security: max-age=15552000; includeSubDomains` on HTTPS / proxied HTTPS responses
