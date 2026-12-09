# Seed data: `seed_listings` (issue #50)

A realistic, **deterministic** inventory for testing and measuring search (#18), RAG (#20) and chat latency. The 7-listing fixture is too small for that.

```bash
cd backend
python manage.py seed_listings                    # 200 listings, seed 42. Does nothing if already seeded
python manage.py seed_listings --reset            # remove seeded data and seed again
python manage.py seed_listings --count 1000 --seed 7
# If the embedding pipeline (#17) is installed, run its backfill afterwards:
# listings are bulk-created, so post_save signals do not fire.
```

**What you get with the defaults (`--count 200 --seed 42`):**

| Category | Listings | Price range (₹) |
|---|---|---|
| Electronics (phones, laptops, tablets, TVs, audio, cameras) | 80 | 350 – 1,10,000 |
| Vehicles (motorbikes, scooters, EVs, cars) | 38 | 37,000 – 14,27,000 |
| Home Appliances | 18 | 1,400 – 42,000 |
| Sports (incl. bicycles) | 17 | 550 – 30,000 |
| Furniture | 13 | 2,800 – 42,000 |
| Fashion | 11 | 1,150 – 12,300 |
| Books | 9 | 950 – 4,800 |
| Gaming | 8 | 11,600 – 36,000 |
| Musical Instruments | 6 | 6,000 – 11,200 |

- **20 Indian cities.** 100+ distinct products, each cycled through before any repeats.
- **Prices** = new price × yearly depreciation^age × condition factor (like new / excellent / good / fair) ± 8%, rounded the way people price things.
- **Descriptions** mention condition, age and specifics (km driven, battery health, shutter count, RAM/SSD), which gives search and RAG something real to match on.
- **Owners** are 14 users named `seed_*` with unusable passwords, so nobody can log in as them. `--reset` deletes only those users and their listings, never real data.
- The same `--seed` and `--count` always produce the same rows, so evals and benchmarks agree across machines (row IDs depend on what is already in the DB).
