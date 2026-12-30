# Supplement Hub

A responsive Flask storefront for sports nutrition. Compare supplements across six categories, save favorites, manage a cart and follow orders from checkout to delivery. Sellers manage listings and the store owner controls inventory, accounts and order fulfillment.

![Supplement Hub sports nutrition collection](public/hero.webp)

## Features

- Search by product, brand or category. Sort by price or newest listing.
- Guest wishlist and cart on this device, account checkout and order history.
- USD prices and cash on delivery. No payment cards are collected.
- Buyer, seller and administrator permissions. Only the administrator can enable sellers.
- Transactional stock updates, repeat submission protection and stock restoration on cancellation.
- Validated product photos, CSRF-protected forms, session revocation and password hashing.

## Local development

Use Python 3.12. From a fresh checkout run the following commands.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python setup_admin.py
python main.py
```

On Windows activate the environment with `.venv\\Scripts\\Activate.ps1` in PowerShell. Open [localhost](http://127.0.0.1:5000) and sign in with the username `admin` and your chosen password. The setup command creates a private local environment file and refuses to replace an existing one.

The first request initializes the schema and starter catalog. The original demo accounts, order records and environment files are excluded. To change the password on an existing account, use Profile.

## Deployment

Import the repository in Vercel with the Flask preset and the project root. Public assets live under `public/`. Set production environment variables privately and redeploy.

| Variable | Purpose |
| --- | --- |
| SECRET_KEY | Random session signing key of at least 32 characters |
| ADMIN_PASSWORD_HASH | Werkzeug password hash for the first admin login |
| DATABASE_URL | Pooled PostgreSQL connection string for persistent orders |

Use a dedicated empty database for a new store. SQLite is the local development default. Without production settings the hosted catalog is read-only. Review the example catalog, prices, availability and shipping terms before offering products for sale.

## Project structure

- `main.py` configures Flask, catalog routes and security headers.
- `models.py` defines the SQLAlchemy schema and initial data.
- `accounts.py`, `orders.py` and `management.py` implement store workflows.
- `templates/` and `public/` contain the responsive UI and self-hosted assets.

The images illustrate the starter catalog. Brand names belong to their respective owners. Font licenses are included in `public/fonts/`.
