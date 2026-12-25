# Free OpenStreetMap setup

MedNexora now finds nearby hospitals using OpenStreetMap data. It needs no
Google Cloud project, billing account, API key, or frontend environment value.

## What to do

1. Remove any `GOOGLE_*` variables from `backend/.env`; no map key is needed.
2. Optionally set a real contact in `backend/.env` before deploying publicly:

```env
OPENSTREETMAP_USER_AGENT="MedNexora/1.0 (contact: support@your-domain.example)"
OPENSTREETMAP_SEARCH_RADIUS_METERS=10000
OPENSTREETMAP_MAX_RESULTS=20
OPENSTREETMAP_REQUEST_TIMEOUT_SECONDS=15
```

3. Restart the FastAPI server. Patient location search and nearby-hospital
   discovery work immediately.

## Services used

- **Nominatim** turns a manually entered address into coordinates.
- **Overpass API** finds nearby `amenity=hospital` and `healthcare=hospital`
  records from OpenStreetMap.

The backend sends the requests, so the browser talks only to MedNexora. It
throttles Nominatim requests to one per second, caches nearby searches for one
minute, and fails over between two public Overpass endpoints. If both are
unavailable, the patient dashboard automatically shows nearby verified
MedNexora partner records instead of an error screen.

## Important limits

This is free, but it is not an unlimited commercial service. The public
Nominatim endpoint permits moderate, user-triggered searches at no more than
one request per second and requires app identification and attribution. Public
Overpass instances are shared and may be overloaded. For substantial traffic,
use a self-hosted OpenStreetMap/Nominatim/Overpass setup or obtain a provider
with a service agreement.

Map results may have incomplete addresses, contact details, or opening hours.
They do not verify clinical specialties, bed capacity, emergency availability,
appointments, or booking eligibility. The patient interface therefore shows a
map/call action only for these external records and visibly credits
OpenStreetMap contributors.

## API routes

- `GET /api/hospitals/discover?lat=11.0168&lon=76.9558&radius_meters=10000`
- `POST /api/hospitals/geocode` with `{ "address": "Nellore, Andhra Pradesh" }`

## Google Places production configuration

Google Places (New) is now the preferred production provider. Enable Places
API (New) and Geocoding API, then configure the server-only key in
`backend/.env`:

```env
GOOGLE_MAPS_API_KEY="server-side-key-only"
GOOGLE_PLACES_SEARCH_RADIUS_METERS=10000
GOOGLE_PLACES_MAX_RESULTS=20
```

Do not expose this key with a `NEXT_PUBLIC_` prefix. Restrict it by API and,
where possible, backend-server egress/IP. Without a Google key, MedNexora uses
the explicitly labelled OpenStreetMap directory. When live discovery fails,
the UI shows a clear unavailable notice and labels any internal result as a
MedNexora verified fallback rather than presenting it as live discovery.
