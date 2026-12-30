# Supplement Hub

[Open the live demo](https://supplement-hub-seven.vercel.app/) · [Browse products](https://supplement-hub-seven.vercel.app/shop)

A responsive Flask storefront for sports nutrition in Egypt. Compare supplements across six categories, save favorites, manage a cart and follow orders from checkout to delivery. Sellers manage listings and the store owner controls inventory, accounts and order fulfillment.

[Google and Facebook setup in Arabic](SOCIAL-LOGIN.md) · [Privacy and account deletion](https://supplement-hub-seven.vercel.app/privacy)

## Features

- Filter by budget and category. Search by product, brand, pack size or flavor.
- Compare up to three packs and sort by pack price, cost per serving or newest listing.
- Shop the three interactive product photos in the homepage banner.
- Guest wishlist and cart on this device, account checkout and order history.
- EGP prices and demo checkout. No cards are collected or orders shipped.
- Optional Google Identity Services and Facebook Login. Provider IDs stay separate from local accounts.
- Buyer, seller and administrator permissions. Only the administrator can enable sellers.
- Transactional stock updates, repeat submission protection and stock restoration on cancellation.
- Validated product photos, CSRF-protected forms, session revocation and password hashing.

## Egyptian catalog

The 24 products from 11 brands in [catalog.json](catalog.json) include dated EGP prices, pack sizes, servings and retailer links. Photos and reference prices come from [Muscle Hub Egypt](https://musclehubegy.com/) as checked on 30 December 2026. Prices are a snapshot and availability is simulated. Check the retailer and packaging before any purchase. Names and images belong to their respective owners. Obtain permission for commercial use.

The one-time catalog update archives USD listings while preserving their IDs, past order prices, accounts and permissions. Set a new EGP price and review the category to republish a legacy listing. Browser cart and wishlist keys are separate for EGP. Existing databases keep administrator changes across deployments. Changing a product identity or its price clears the associated retailer reference. Edit published prices in the dashboard, not by editing the seed file.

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

- `social.py` verifies provider identities and implements social account removal.

Font licenses are included in `public/fonts/`.

## Hosted demonstration

The live deployment is for a small student project. Use fictitious contact and delivery details. A demo order never initiates a charge or shipment.

For a separate demo deployment, connect a **private** Vercel Blob store, set `STORE_MODE=demo`, and set `STORE_DATA_KEY` to a fresh Fernet key in the production environment alongside the signing key and password hash. Never commit the keys or the storage token. Use the command below to generate a key on your own machine.

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

The demo reads a private encrypted SQLite snapshot into a new temporary file per request. Updates use ETag preconditions. A conflict requires a refresh and review. This storage mode has an 8 MiB database cap and is intended for low traffic. Keep the data key backed up privately. Rotating it requires re-encrypting the snapshot first.

For a commercial launch use a suitable hosting plan, a dedicated PostgreSQL database, production secrets and reviewed business policies. Setting DATABASE_URL selects PostgreSQL and starts a separate database. Demo data is never imported automatically.

## Verification

Run `python -m unittest discover -s tests -v` from the repository root with dependencies installed. The suite creates isolated temporary databases. It covers public product pages, account permissions, CSRF, image uploads, checkout validation, rollback, order status transitions and cancellation. Additional tests exercise catalog migration, currency handling and simulated social provider responses. Real provider login still needs configured developer apps.
